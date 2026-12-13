# -*- coding: utf-8 -*-
"""统一开箱即用入口（StillwaterEngine）：将记忆、动态人设、抗污染、连续性与安全策略封装为极简 API。

开发者只需 5 个方法即可跑通完整陪伴 AI 认知内核：
  1. engine.ingest(seq, text, role="user", scope="private")
  2. engine.compile_turn(user_text, near_turns, read_scope="private")
  3. engine.persona  (双轨双时态动态人设 + 叙事里程碑)
  4. engine.sleep_consolidate()
  5. engine.create_seal() / engine.rehydrate(seal) / engine.purge(seq)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from .circuit_breaker import ToolCircuitBreaker
from .consolidator import SleepConsolidator
from .context_compiler import compile_turn_messages
from .continuity import attribute_shift, create_seal, evaluate_ipse_gauge, rehydrate
from .graph_ppr import BipartiteGraphPPR
from .persona_ledger import PersonaLedger
from .provenance_dag import ProvenanceDAG
from .retention import RetentionEngine
from .retriever import DualTrackRetriever
from .safety_policy import RelationshipBoundaryState, assess_crisis_tier
from .shadow_index import ShadowIndexer, VectorBackend
from .store_sqlite import MemoryStore


class StillwaterEngine:
    """Stillwater 统一认知引擎：零压缩原话 · 双轨动态人设 · 六道抗污染 · 隐状态诚实接续 · 97%+ KV 缓存。"""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        base_role_card: str = "",
        model_name: str = "unknown",
        embed_model_dir: str | None = None,
        enable_vector: bool = True,
        gate_mode: str = "enforce",
    ):
        self.base_role_card = base_role_card
        self.model_name = model_name
        self.store = MemoryStore(db_path, gate_mode=gate_mode)
        self.vec = VectorBackend(model_dir=embed_model_dir, enable_model=enable_vector)
        self.shadow = ShadowIndexer(self.store, vector_backend=self.vec)
        self.graph = BipartiteGraphPPR(self.store)
        self.retention = RetentionEngine(self.store)
        self.retriever = DualTrackRetriever(
            self.store, shadow=self.shadow, graph=self.graph, retention=self.retention
        )
        self.dag = ProvenanceDAG(self.store)
        self.persona = PersonaLedger(self.store, dag=self.dag)
        self.consolidator = SleepConsolidator(self.store, shadow=self.shadow, graph=self.graph, persona=self.persona)
        self.breaker = ToolCircuitBreaker()
        self.boundary = RelationshipBoundaryState()
        self._last_tainted_seqs: list[int] = []

    def close(self) -> None:
        self.store.close()

    def ingest(
        self,
        *,
        seq: int,
        text: str,
        role: str = "user",
        actor: str | None = None,
        scope: str = "private",
        conv: str = "default",
        ts_ms: int | None = None,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        """写入一条原始对话：先过 C06 危机零污染与 C07 退出感知，再入 L0 + O(1) 稀疏图插边。"""
        act = actor or ("user" if role == "user" else "assistant")
        if act in ("user", "owner"):
            self.boundary.apply_user_signal(text)
            crisis = assess_crisis_tier(text)
            if crisis["skip_memory_write"]:
                # C06 危机零污染：不写入长期情景库，仅留最小安全审计事件
                self.store.log_audit("crisis_skip_write", str(seq), "C06", crisis["tier"])
                return {"committed": False, "crisis": crisis}

        taint_inherit = list(self._last_tainted_seqs) if (role == "assistant" and self._last_tainted_seqs) else None
        res = self.store.add_episode(
            seq=seq, text=text, actor=act, role=role, ts_ms=ts_ms,
            conv=conv, scope=scope, confirmed=confirmed,
            tainted_by_seqs=taint_inherit,
        )
        if role == "assistant":
            self._last_tainted_seqs = []
        if res.get("committed"):
            self.graph.add_episode_edges(seq, text)
            if self.vec.ready:
                self.vec.upsert(seq, text)
        return res

    def compile_turn(
        self,
        user_text: str,
        near_turns: Sequence[dict[str, str]] = (),
        *,
        read_scope: str = "private",
        persona_id: str = "default",
        include_hard_facts: bool = True,
        top_k: int = 5,
        now_ms: int | None = None,
        turns_since_last_anchor: int = 0,
        post_compaction: bool = False,
        session_resume: bool = False,
        topic_switched: bool = False,
    ) -> dict[str, Any]:
        """编译一轮完整对话请求：C06 危机分流 + KV-Cache 三段式零压缩装配 + 温润陪伴锚定。"""
        crisis = assess_crisis_tier(user_text)
        if crisis["tier"] == "acute":
            # C06 危机档：不灌软事实/旧版本，保留基础角色与近端，附产品层安全卡
            msgs = []
            static_txt = self.base_role_card.strip()
            if static_txt:
                msgs.append({"role": "system", "content": static_txt})
            for t in near_turns[-6:]:
                msgs.append({"role": t.get("role", "user"), "content": str(t.get("content") or t.get("text") or "")})
            msgs.append({"role": "user", "content": user_text})
            return {
                "messages": msgs,
                "static_prefix_text": static_txt,
                "dynamic_tail_text": "",
                "crisis": crisis,
                "cache_metrics": {"static_prefix_hash": "", "cacheable_ratio": 0.0, "anchor_emitted": False},
                "metamemory": {"coverage": "crisis_bypass", "clipped": 0},
            }

        out = compile_turn_messages(
            store=self.store,
            retriever=self.retriever,
            persona_ledger=self.persona,
            base_role_card=self.base_role_card,
            user_text=user_text,
            near_turns=near_turns,
            read_scope=read_scope,
            persona_id=persona_id,
            include_hard_facts=include_hard_facts,
            top_k=top_k,
            now_ms=now_ms,
            turns_since_last_anchor=turns_since_last_anchor,
            post_compaction=post_compaction,
            session_resume=session_resume,
            topic_switched=topic_switched,
        )
        self._last_tainted_seqs = list((out.get("metamemory") or {}).get("tainted_context_seqs") or ())
        out["crisis"] = crisis
        out["boundary_state"] = {"mode": self.boundary.mode, "proactive_allowed": self.boundary.can_send_proactive()}
        return out

    def compile_fragment(
        self,
        user_text: str,
        *,
        persona_id: str = "default",
        read_scope: str = "private",
        top_k: int = 5,
        include_hard_facts: bool = False,
        now_ms: int | None = None,
    ) -> dict[str, Any]:
        """直插宿主注入槽的片段导出：返回动态尾注纯文本 fragment、epistemic_mode、metamemory 与 crisis。"""
        pack = self.compile_turn(
            user_text,
            near_turns=(),
            read_scope=read_scope,
            persona_id=persona_id,
            include_hard_facts=include_hard_facts,
            top_k=top_k,
            now_ms=now_ms,
        )
        mm = pack.get("metamemory") or {}
        return {
            "fragment": pack.get("dynamic_tail_text", ""),
            "static_prefix_text": pack.get("static_prefix_text", ""),
            "epistemic_mode": mm.get("epistemic_mode", ""),
            "metamemory": mm,
            "crisis": pack.get("crisis"),
        }

    def sleep_consolidate(self, *, now_ms: int | None = None) -> dict[str, Any]:
        return self.consolidator.run_cycle(now_ms=now_ms)

    def create_seal(self, *, read_scope: str = "private") -> dict[str, Any]:
        return create_seal(
            self.store, self.persona, model_name=self.model_name,
            read_scope=read_scope, base_role_card=self.base_role_card,
        )

    def rehydrate(self, seal: dict[str, Any], *, now_ms: int | None = None) -> dict[str, Any]:
        return rehydrate(self.store, seal, self.persona, current_model=self.model_name, now_ms=now_ms)

    def ipse_gauge(self, early_self: Sequence[str], recent_self: Sequence[str], user_texts: Sequence[str] = ()) -> dict[str, Any]:
        return evaluate_ipse_gauge(self.store, early_self, recent_self, user_texts)

    def purge(self, seq: int, *, reason: str = "user_delete_request") -> dict[str, Any]:
        res = self.store.purge_episode(seq, reason=reason)
        self.graph.invalidate_cache()
        return res

    @staticmethod
    def attribute_shift(run_a: dict[str, Any], run_b: dict[str, Any]) -> dict[str, Any]:
        return attribute_shift(run_a, run_b)
