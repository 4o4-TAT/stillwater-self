# -*- coding: utf-8 -*-
"""统一动态人设账本（双轨双时态 CONTRACT/PORTRAIT + McAdams 叙事身份里程碑 + I1–I8 全强制校验）。

学术依据：
  - McAdams (1995/2020) Three-Domain & Narrative Identity：人格连续性来自真实共同经历的叙事脉络，而非死板静态标签
  - Fleeson (2012/2015) Whole Trait Theory (WTT)：跨情境的表达波动（私聊撒娇/群聊克制）是活人弹性，不入账本、不打浮点强度
  - Parfit / Locke Diachronic Identity：连续 ≠ 不变，变化有 L0 原话出处即成长，无出处即漂移（C09）

全量落地的 8 条硬不变式（I1–I8，彻底消除旧文档间的浮点曲线冲突）：
  I1 只增不改：每次修订生成 version+1，旧版写 t_valid_to 与 status='superseded'
  I2 零静默演化：candidate → confirmed 必须同时有匹配权限的签发者 + 非空 L0 原话 evidence_seq
  I3 契约无矛盾：同一 scope 交集内的 confirmed CONTRACT 之间不得存在显式/极性互斥冲突
  I4 零数值化人格：禁止任何浮点强度、情绪分、p(t) 曲线系数进入账本
  I5 单向依赖：CONTRACT 变更严禁引用 PORTRAIT 自述作为门控依据
  I6 运行时差异不入账：runtime_diff / experience_score / model_switch / runtime_scope 一律拒收
  I7 自生成不得冒充事实：self_autophagy / p10 / o12 / her_reply 一律拒收为 CONTRACT 依据
  I8 偏好与表现不生成画像：PORTRAIT 候选只允许 his_explicit_statement + 真实 L0 evidence_seq
"""
from __future__ import annotations

import json
import time
from typing import Any

from .claim_align import align_claim_pair
from .provenance_dag import ProvenanceDAG
from .write_gate import EMOTION_WORDS, normalize_scope, scope_allows

TRACKS = ("CONTRACT", "PORTRAIT")
AUTHORITIES = ("init_frozen", "her_authored", "her_confirm", "owner_proposed")
VALID_SIGNERS = {
    "init_frozen": {"owner", "l0_genesis"},
    "her_authored": {"her", "self", "companion"},
    "her_confirm": {"her", "self", "companion"},
    "owner_proposed": {"her", "self", "companion", "owner"},
}
FORBIDDEN_RUNTIME_SOURCES = {"runtime_diff", "experience_score", "model_switch", "channel_adaptation", "assembly_diff"}
FORBIDDEN_SELF_GEN_SOURCES = {"self_autophagy", "p10", "o12", "her_output", "her_reply"}
FORBIDDEN_PORTRAIT_ORIGINS = {"his_preference", "her_behavior", "her_rendition", "adapted_reply"}
NUMERIC_TRAIT_KEYS = {"strength", "weight", "score", "intensity", "decay", "mood", "valence", "arousal", "p_t"}


def _now_ms() -> int:
    return int(time.time() * 1000)


class PersonaLedger:
    """与 MemoryStore 共享同一 SQLite3 事务库与 L0 source_seq 的动态人设内核。"""

    def __init__(self, store, *, dag: ProvenanceDAG | None = None):
        self.store = store
        self.dag = dag or ProvenanceDAG(store)

    def _validate_invariants(self, payload: dict[str, Any]) -> tuple[bool, str, str]:
        track = str(payload.get("track") or "").upper()
        if track not in TRACKS:
            return False, "SCHEMA", f"非法 track: {track}"

        # I4：零数值化人格 + 零情绪词
        for k in payload:
            if k.lower() in NUMERIC_TRAIT_KEYS:
                return False, "I4", f"禁止数值化/情绪化人格字段: {k}"
        text = str(payload.get("text") or "").strip()
        if not text:
            return False, "I1", "人设条文 text 不能为空"
        low = text.lower()
        if any(w in low for w in ("salience", "valence", "arousal", "mood=", "energy=")):
            return False, "I4", "条文禁止包含情绪/强度数值标记"

        # I6：运行时差异不入账
        src = str(payload.get("source") or payload.get("origin") or "").strip().lower()
        if src in FORBIDDEN_RUNTIME_SOURCES or payload.get("runtime_scope"):
            return False, "I6", f"运行时差异禁止写入人设账本: source={src}"

        # I7：自生成内容不得作为 CONTRACT 事实依据
        if src in FORBIDDEN_SELF_GEN_SOURCES and (track == "CONTRACT" or payload.get("as_fact")):
            return False, "I7", f"自生成回流禁止写入 CONTRACT/事实: source={src}"

        # I5：CONTRACT 变更严禁引用 PORTRAIT 作依据
        support_node = str(payload.get("support_node") or "")
        if track == "CONTRACT" and support_node.startswith("portrait:"):
            return False, "I5", "CONTRACT 变更严禁以 PORTRAIT 自述作为门控依据"

        # I8：PORTRAIT 候选只允许 his_explicit_statement
        origin = str(payload.get("origin") or "his_explicit_statement").strip().lower()
        if track == "PORTRAIT" and (origin in FORBIDDEN_PORTRAIT_ORIGINS or origin != "his_explicit_statement"):
            return False, "I8", f"PORTRAIT 候选来源不合法: {origin}（仅允许 his_explicit_statement）"

        return True, "", ""

    def _check_contract_conflicts(self, entry_id: str, text: str, scope: str, explicit_conflicts: list[str] | None = None) -> list[dict[str, Any]]:
        """I3：检查同 scope 交集内的已确认 CONTRACT 是否存在显式或极性冲突。"""
        rows = self.store.conn.execute(
            "SELECT entry_id, version, scope, text FROM persona_entries WHERE track='CONTRACT' AND status='confirmed' AND entry_id != ?",
            (entry_id,),
        ).fetchall()
        conflicts = []
        exp = set(explicit_conflicts or ())
        for r in rows:
            # 判断两 scope 是否有交集（任一为 public 或相同，或一为 private）
            has_overlap = (r["scope"] == scope) or ("public" in (r["scope"], scope)) or ("private" in (r["scope"], scope))
            if not has_overlap:
                continue
            if r["entry_id"] in exp:
                conflicts.append({"entry_id": r["entry_id"], "reason": "显式声明互斥"})
                continue
            al = align_claim_pair(text, r["text"])
            if al["decision"] == "conflict":
                conflicts.append({"entry_id": r["entry_id"], "reason": al["reason"]})
        return conflicts

    def propose(
        self,
        *,
        entry_id: str,
        track: str,
        text: str,
        evidence_seq: int | None,
        authority: str = "her_confirm",
        scope: str = "private",
        origin: str = "his_explicit_statement",
        source: str = "",
        support_node: str = "",
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """提交人设候选条目（仅入 candidate，零静默生效）。"""
        payload = {
            "track": track, "text": text, "origin": origin, "source": source,
            "support_node": support_node, **(extra or {}),
        }
        ok, rule, msg = self._validate_invariants(payload)
        if not ok:
            self.store.log_audit("persona_reject", entry_id, rule, msg)
            return {"committed": False, "rule": rule, "reason": msg}

        if authority not in AUTHORITIES:
            return {"committed": False, "rule": "SCHEMA", "reason": f"非法 authority: {authority}"}

        norm_scope = normalize_scope(scope)
        # 校验 evidence_seq 是否真实存在于 L0（若提供）
        if evidence_seq is not None:
            ep = self.store.get_episode(int(evidence_seq))
            if not ep:
                return {"committed": False, "rule": "I2", f"reason": f"L0 原话 seq={evidence_seq} 不存在"}
            if track.upper() == "CONTRACT" and ep["trust_tier"] == "L2_self_utterance":
                return {"committed": False, "rule": "I7", "reason": "普通自产回复不得单独充当 CONTRACT 的 L0 依据"}

        cur_max = self.store.conn.execute(
            "SELECT COALESCE(MAX(version), 0) FROM persona_entries WHERE entry_id=?",
            (entry_id,),
        ).fetchone()[0]
        next_ver = int(cur_max) + 1
        now = _now_ms()

        cur = self.store.conn.execute(
            """INSERT INTO persona_entries(entry_id, version, track, scope, authority, origin,
               status, text, evidence_seq, signed_by, warrant_seq, supersedes_ver, conflicts_with_json,
               t_valid_from, t_valid_to, t_recorded_at)
               VALUES(?,?,?,?,?,?,'candidate',?,?, '', NULL, ?, '[]', ?, NULL, ?)""",
            (entry_id, next_ver, track.upper(), norm_scope, authority, origin, text.strip(),
             evidence_seq, cur_max if cur_max > 0 else None, now, now),
        )
        pid = cur.lastrowid
        if evidence_seq is not None:
            self.dag.add_evidence_link(f"persona:{entry_id}@v{next_ver}", f"ep:{evidence_seq}", "direct_quote")
        self.store.conn.commit()
        return {"committed": True, "pid": pid, "entry_id": entry_id, "version": next_ver, "status": "candidate"}

    def confirm(
        self,
        *,
        entry_id: str,
        version: int,
        signed_by: str,
        evidence_seq: int | None = None,
        explicit_conflicts: list[str] | None = None,
    ) -> dict[str, Any]:
        """I1 + I2 + I3 签署生效：必须匹配签发权限 + 非空 L0 证据 + 同 scope CONTRACT 无冲突；旧版写 t_valid_to。"""
        row = self.store.conn.execute(
            "SELECT * FROM persona_entries WHERE entry_id=? AND version=?",
            (entry_id, version),
        ).fetchone()
        if not row:
            return {"confirmed": False, "rule": "NOT_FOUND", "reason": "未找到候选条目"}
        if row["status"] != "candidate":
            return {"confirmed": False, "rule": "STATE", "reason": f"状态 {row['status']} 不可 confirm"}

        # I2 权限校验
        allowed = VALID_SIGNERS.get(row["authority"], {"her"})
        signer = (signed_by or "").strip().lower()
        if signer not in allowed:
            self.store.log_audit("persona_confirm_deny", entry_id, "I2", f"签发者 {signed_by} 无权签署 {row['authority']}")
            return {"confirmed": False, "rule": "I2", "reason": f"签发者 {signed_by} 不具备 {row['authority']} 签署权"}

        # I2 L0 证据校验
        ev_seq = evidence_seq if evidence_seq is not None else row["evidence_seq"]
        if ev_seq is None or not self.store.get_episode(int(ev_seq)):
            self.store.log_audit("persona_confirm_deny", entry_id, "I2", "缺少有效 L0 evidence_seq")
            return {"confirmed": False, "rule": "I2", "reason": "candidate→confirmed 必须具备非空且存在的 L0 原话 evidence_seq"}

        # I3 同 scope CONTRACT 冲突检查
        if row["track"] == "CONTRACT":
            conflicts = self._check_contract_conflicts(entry_id, row["text"], row["scope"], explicit_conflicts)
            if conflicts:
                self.store.log_audit("persona_conflict_deny", entry_id, "I3", json.dumps(conflicts, ensure_ascii=False))
                return {"confirmed": False, "rule": "I3", "reason": "与现行同域 CONTRACT 冲突", "conflicts": conflicts}

        now = _now_ms()
        with self.store.conn:
            # I1 只增不改：把同 entry_id 的旧 confirmed 标记为 superseded 并写 t_valid_to
            self.store.conn.execute(
                """UPDATE persona_entries
                   SET status='superseded', t_valid_to=?, warrant_seq=?
                   WHERE entry_id=? AND status='confirmed' AND version != ?""",
                (now, int(ev_seq), entry_id, version),
            )
            self.store.conn.execute(
                """UPDATE persona_entries
                   SET status='confirmed', signed_by=?, evidence_seq=?, warrant_seq=?, t_valid_from=?
                   WHERE entry_id=? AND version=?""",
                (signed_by, int(ev_seq), int(ev_seq), now, entry_id, version),
            )
        self.dag.add_evidence_link(f"persona:{entry_id}@v{version}", f"ep:{ev_seq}", "confirmed_l0")
        return {"confirmed": True, "entry_id": entry_id, "version": version, "evidence_seq": int(ev_seq)}

    def retire(self, *, entry_id: str, signed_by: str, warrant_seq: int, reason: str = "") -> dict[str, Any]:
        """动态人设优雅退役：不删原文，写 t_valid_to + warrant_seq（她可以说“我以前那样，后来想通了”）。"""
        row = self.store.conn.execute(
            "SELECT * FROM persona_entries WHERE entry_id=? AND status='confirmed' ORDER BY version DESC LIMIT 1",
            (entry_id,),
        ).fetchone()
        if not row:
            return {"retired": False, "reason": "未找到在役条目"}
        if row["authority"] == "init_frozen" and (signed_by or "").lower() not in ("owner", "l0_genesis"):
            return {"retired": False, "rule": "I2", "reason": "init_frozen 不可被非 L0 主体退役"}
        now = _now_ms()
        self.store.conn.execute(
            "UPDATE persona_entries SET status='retired', t_valid_to=?, warrant_seq=? WHERE pid=?",
            (now, int(warrant_seq), row["pid"]),
        )
        self.store.log_audit("persona_retire", entry_id, "C09", reason, {"version": row["version"], "warrant_seq": warrant_seq})
        self.store.conn.commit()
        return {"retired": True, "entry_id": entry_id, "version": row["version"], "warrant_seq": int(warrant_seq)}

    def active_view(self, *, track: str | None = None, read_scope: str = "private") -> list[dict[str, Any]]:
        """只返回 confirmed 条目；未签署的 candidate 永不进入生效视图（INV-IDENTITY-01）。"""
        q = "SELECT * FROM persona_entries WHERE status='confirmed'"
        params: list[Any] = []
        if track:
            q += " AND track=?"
            params.append(track.upper())
        q += " ORDER BY entry_id ASC, version DESC"
        rows = self.store.conn.execute(q, params).fetchall()
        return [dict(r) for r in rows if scope_allows(r["scope"], read_scope)]

    def add_milestone(self, *, title: str, source_seq: int, scope: str = "private") -> dict[str, Any]:
        """McAdams 叙事身份里程碑：必须指向真实 L0 原话，绝不编造虚构经历。"""
        ep = self.store.get_episode(int(source_seq))
        if not ep:
            return {"committed": False, "rule": "C09", "reason": f"里程碑必须指向真实 L0 seq={source_seq}"}
        norm_scope = normalize_scope(scope or ep["scope"])
        cur = self.store.conn.execute(
            """INSERT INTO narrative_milestones(title, source_seq, event_id, scope, created_at, status)
               VALUES(?,?,?,?,?,'active')""",
            (title.strip(), int(source_seq), ep.get("event_id") or "", norm_scope, _now_ms()),
        )
        self.store.conn.commit()
        return {"committed": True, "mid": cur.lastrowid, "source_seq": int(source_seq)}

    def active_milestones(self, *, read_scope: str = "private", limit: int = 8) -> list[dict[str, Any]]:
        rows = self.store.conn.execute(
            "SELECT * FROM narrative_milestones WHERE status='active' ORDER BY mid DESC LIMIT ?",
            (limit * 2,),
        ).fetchall()
        out = [dict(r) for r in rows if scope_allows(r["scope"], read_scope)]
        return list(reversed(out[:limit]))
