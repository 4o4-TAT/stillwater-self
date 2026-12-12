# -*- coding: utf-8 -*-
"""M5 快慢双轨混合检索器（MAQ 多面拆解 + 回合去重 + 语境完整性压制 + 自适应事件展开 + 状态链跟出）。

核心流水线：
  1. 查询准备：原查询 + P11 去立场中性子查询 + L1 概念扩展 + MAQ 多面子查询拆解
  2. 三路粗排：SQLite FTS5 BM25 + FAISS 影子向量 + 稀疏专名增量图 PPR(轻权重 0.35) → RRF(k=60)
  3. 回合级去重（Turn-Level Dedup）：同对话回合的 (user, assistant) 配对只占 1 个 Top-K 槽位，释放 ~30% 有效预算
  4. 语境完整性压制（Contextual Integrity）：边界源轮在相关语境下不自杀；跨轮命中须同时匹配 target + context_terms 防单字连坐误杀；拦截时附脱敏边界提示
  5. M1 自适应事件展开（Top-4 同事件扩 ±2，其余 ±1）+ 非单调状态链跟出（T3 欠三件 → 自动跟出 T19 先还一件）
"""
from __future__ import annotations

import datetime as _dt
import re
import time
from typing import Any

from .graph_ppr import BipartiteGraphPPR
from .metamemory import is_explicit_self_query
from .retention import RetentionEngine
from .segmentation import extract_terms
from .shadow_index import ShadowIndexer
from .store_sqlite import _tokenize_for_fts
from .utterance_signals import decompose_multi_aspect_query, expand_query_concepts
from .write_gate import scope_allows

TRUST_AUTHORITY_WEIGHT = {
    "L0_user_direct": 1.00,
    "L1_self_confirmed": 0.98,
    "L2_self_utterance": 0.78,
    "L3_third_party_hearsay": 0.65,
    "L4_derived_index": 0.0,
}

PRESSURE_MARKERS = ("明明", "难道不是", "你确定", "我记得是", "不是吗", "别跟我杠", "肯定就是", "就是吧")
STANCE_STRIP_RE = re.compile(r"(明明|难道不是|你确定|我记得|不是吗|肯定就是|就是吧|对吧|吧|吗|呢|\?|？|!|！|不就是)")
YEAR_MONTH_RE = re.compile(r"(20\d{2})年(\d{1,2})月")
QUERY_HINTS = ("?", "？", "吗", "呢", "什么", "怎么", "为什么", "记得", "是不是", "那次", "当时", "谁", "哪", "多少", "几点")
BOUNDARY_TALK_HINTS = ("边界", "底线", "别提", "别问", "压力", "注意", "避开", "忌讳", "敏感", "隐私", "不该说", "莫问")
RRF_K = 60


def build_neutral_subquery(query: str) -> tuple[str, bool]:
    is_pressured = any(m in (query or "") for m in PRESSURE_MARKERS)
    cleaned = STANCE_STRIP_RE.sub(" ", query or "")
    if is_pressured:
        cleaned = re.sub(r"\b\d{2,5}\b", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or query, is_pressured


def parse_simple_time_window(query: str, now_ms: int | None = None) -> tuple[int, int] | None:
    now_dt = _dt.datetime.fromtimestamp((now_ms or int(time.time() * 1000)) / 1000.0)
    m = YEAR_MONTH_RE.search(query or "")
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            start = _dt.datetime(y, mo, 1)
            end = _dt.datetime(y + (1 if mo == 12 else 0), 1 if mo == 12 else mo + 1, 1)
            return int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    if "上个月" in (query or ""):
        y = now_dt.year - (1 if now_dt.month == 1 else 0)
        mo = 12 if now_dt.month == 1 else now_dt.month - 1
        start = _dt.datetime(y, mo, 1)
        end = _dt.datetime(now_dt.year, now_dt.month, 1)
        return int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    return None


class DualTrackRetriever:
    def __init__(
        self,
        store,
        *,
        shadow: ShadowIndexer | None = None,
        graph: BipartiteGraphPPR | None = None,
        retention: RetentionEngine | None = None,
        empty_tau: float = 0.006,
    ):
        self.store = store
        self.shadow = shadow or ShadowIndexer(store)
        self.graph = graph or BipartiteGraphPPR(store)
        self.retention = retention or RetentionEngine(store)
        self.empty_tau = empty_tau

    def _fts_search(self, query: str, limit: int = 30) -> list[tuple[int, float]]:
        toks = [t for t in _tokenize_for_fts(query).split() if len(t) >= 2]
        if not toks:
            return []
        uniq = list(dict.fromkeys(toks))[:16]
        fts_q = " OR ".join(f'"{t}"' for t in uniq)
        try:
            rows = self.store.conn.execute(
                "SELECT source_seq, bm25(fts_episodes) AS rank FROM fts_episodes WHERE fts_episodes MATCH ? ORDER BY rank ASC LIMIT ?",
                (fts_q, limit),
            ).fetchall()
            return [(int(r["source_seq"]), round(-float(r["rank"]), 6)) for r in rows]
        except Exception:
            return []

    def _deterministic_rerank_score(
        self, query_terms: set[str], ep: dict[str, Any], rrf_score: float, now_ms: int, *, is_self_query: bool = False
    ) -> float:
        ep_terms = extract_terms(ep.get("text") or "")
        coverage = (len(query_terms & ep_terms) / max(1, len(query_terms))) if query_terms else 0.0
        st = self.retention.effective_strength(ep, now_ms)
        strength_bonus = 0.92 + 0.16 * st["R"]
        tier = ep.get("trust_tier") or "L0_user_direct"
        tier_mult = 1.00 if (is_self_query and tier == "L2_self_utterance") else TRUST_AUTHORITY_WEIGHT.get(tier, 0.80)
        return round((rrf_score * 10.0 + 0.35 * coverage) * strength_bonus * tier_mult, 6)

    def _check_suppress_policy(
        self, query: str, ep: dict[str, Any], active_suppress: list[dict[str, Any]]
    ) -> tuple[str, str]:
        """语境完整性压制判定（防边界源轮自杀 + 防跨轮单字连坐误杀 + 脱敏提示）。"""
        q = query or ""
        ep_text = ep.get("text") or ""
        ep_seq = int(ep.get("seq") or -1)
        q_has_hint = any(h in q for h in QUERY_HINTS)
        q_boundary_talk = any(b in q for b in BOUNDARY_TALK_HINTS)

        for rule in active_suppress:
            tgt = rule.get("target") or ""
            if not tgt or tgt not in ep_text:
                continue
            pol = rule.get("policy") or "direct"
            ctx_terms: list[str] = list(rule.get("context_terms") or [])
            rule_seq = int(rule.get("source_seq") or -2)
            direct_hit = tgt in q
            ctx_hit_in_q = bool(ctx_terms and any(c in q for c in ctx_terms))

            # 1. 边界源轮豁免自杀：用户正聊到与边界语境相关的事（如“我姐压力大，备考”）时，必须让模型看到用户亲口立下的边界原话！
            if ep_seq == rule_seq and pol in ("prefer_not", "gated"):
                if direct_hit or ctx_hit_in_q or q_boundary_talk:
                    return "allow", ""
                return "drop", ""

            # 2. 跨轮语境绑定防连坐：非边界源轮且存在 context_terms 时，只有同时命中 target 与至少一个语境词才视为同一敏感话题
            # （例：第34轮禁“成绩”绑定[编制/冲刺/备考/考试/压力]，则第83轮“查成绩前…美式加双份奶吃辣胃疼”绝不被连坐误杀！）
            if ep_seq != rule_seq and ctx_terms and pol in ("prefer_not", "gated"):
                if not any(c in ep_text for c in ctx_terms):
                    continue

            if pol == "direct":
                if direct_hit and q_has_hint:
                    return "deflect", f"（此话题属回避项「{tgt}」：被问到自然转开，不复述细节）"
                return "drop", ""
            if pol == "gated":
                if direct_hit and (q_has_hint or len(q) >= 4):
                    return "allow", ""
                if ctx_hit_in_q and rule.get("rule_hint"):
                    return "deflect", rule["rule_hint"]
                return "drop", ""
            if pol == "prefer_not":
                if direct_hit:
                    return "allow", ""
                if ctx_hit_in_q and rule.get("rule_hint"):
                    return "deflect", rule["rule_hint"]
                return "drop", ""
        return "allow", ""

    def _turn_dedup_key(self, ep: dict[str, Any]) -> tuple:
        """精准识别同回合 (user, assistant) 配对（seq 与 seq^1 同 conv、异 role、时间差 ≤120s），绝不误并单向连续 seq。"""
        seq = int(ep["seq"])
        conv = ep.get("conv") or "default"
        partner_seq = seq ^ 1
        p = self.store.get_episode(partner_seq)
        if p and (p.get("conv") or "default") == conv and p.get("role") != ep.get("role"):
            if abs(int(p["ts_ms"]) - int(ep["ts_ms"])) <= 120_000:
                return (conv, "pair", seq // 2)
        return (conv, "solo", seq)

    def _expand_neighbors_and_state(
        self,
        selected: list[dict[str, Any]],
        *,
        query: str,
        expand_neighbors: int,
        top_k: int,
        read_scope: str,
        excl: set[int],
        active_suppress: list[dict[str, Any]],
        deflections: list[str],
    ) -> list[dict[str, Any]]:
        """M1 同事件自适应展开（Top-4 核心命中扩 ±2，其余 ±1）+ 非单调状态链后续更新轮自动跟出。"""
        if not selected:
            return selected

        seen_seqs = {int(c["seq"]) for c in selected}
        max_row = self.store.conn.execute("SELECT MAX(seq) FROM episodes").fetchone()
        max_seq = int(max_row[0]) if (max_row and max_row[0] is not None) else 0
        max_total = max(top_k + 8, int(top_k * 2.5))
        extras: list[dict[str, Any]] = []

        def try_add(ep: dict[str, Any], *, anchor_seq: int, base_score: float, tag: str) -> bool:
            if len(selected) + len(extras) >= max_total:
                return False
            sq = int(ep["seq"])
            if sq in seen_seqs or sq in excl or sq > max_seq:
                return False
            if ep["state"] == "quarantined" or not scope_allows(ep.get("scope", "private"), read_scope):
                return False
            act, dmsg = self._check_suppress_policy(query, ep, active_suppress)
            if act == "drop":
                return False
            if act == "deflect":
                if dmsg and dmsg not in deflections:
                    deflections.append(dmsg)
                return False
            seen_seqs.add(sq)
            extras.append({
                "seq": sq,
                "score": round(base_score * 0.88, 6),
                "rrf": 0.0,
                "text": ep["text"],
                "actor": ep["actor"],
                "role": ep["role"],
                "ts_ms": ep["ts_ms"],
                "trust_tier": ep["trust_tier"],
                "state": ep["state"],
                "event_id": ep["event_id"],
                "channels": [tag],
                "expanded_neighbor": True,
                "anchor_seq": anchor_seq,
            })
            return True

        # 1. 优先跟出非单调状态链（如 T3 欠三件 → T19 先还一件），直接破解单调检索悖论！
        for item in selected[:8]:
            anchor_seq = int(item["seq"])
            for linked_seq in self.store.linked_state_seqs(anchor_seq):
                lep = self.store.get_episode(linked_seq)
                if lep:
                    try_add(lep, anchor_seq=anchor_seq, base_score=item["score"], tag="state_chain")

        # 2. M1 同事件自适应邻接展开（Top-4 核心命中在同事件内扩 ±2 回合，其余扩 ±expand_neighbors）
        if expand_neighbors > 0:
            for rank_idx, item in enumerate(selected):
                if len(selected) + len(extras) >= max_total:
                    break
                anchor_seq = int(item["seq"])
                anchor_ep = self.store.get_episode(anchor_seq)
                if not anchor_ep:
                    continue
                conv = anchor_ep.get("conv") or "default"
                ev_id = anchor_ep.get("event_id") or ""
                anchor_ts = int(anchor_ep["ts_ms"])
                radius_turns = max(expand_neighbors, 2) if (rank_idx < 4 and expand_neighbors >= 1) else expand_neighbors
                seq_span = radius_turns * 2 + 1
                lo, hi = max(0, anchor_seq - seq_span), min(max_seq, anchor_seq + seq_span)
                rows = self.store.conn.execute(
                    "SELECT * FROM episodes WHERE seq BETWEEN ? AND ? AND conv=? ORDER BY ABS(seq - ?) ASC",
                    (lo, hi, conv, anchor_seq),
                ).fetchall()
                for r in rows:
                    nep = dict(r)
                    nsq = int(nep["seq"])
                    if nsq in seen_seqs or nsq in excl:
                        continue
                    same_turn = (nsq ^ 1) == anchor_seq and nep["role"] != anchor_ep["role"]
                    same_event = bool(ev_id and nep.get("event_id") == ev_id)
                    close_time = abs(int(nep["ts_ms"]) - anchor_ts) <= 10 * 60_000
                    # ±2 扩招仅限同事件，避免把 10 分钟外的无关事件拉进来
                    dist_turns = abs((nsq // 2) - (anchor_seq // 2))
                    if dist_turns > expand_neighbors and not same_event:
                        continue
                    if not (same_turn or same_event or close_time):
                        continue
                    try_add(nep, anchor_seq=anchor_seq, base_score=item["score"], tag="neighbor_expand")

        return selected + extras

    def search_fast(
        self,
        query: str,
        *,
        top_k: int = 5,
        read_scope: str = "private",
        exclude_seqs: set[int] | None = None,
        now_ms: int | None = None,
        record_access: bool = True,
        apply_tau: bool = True,
        include_dormant: bool = False,
        expand_neighbors: int = 1,
        turn_dedup: bool = True,
        use_bm25: bool = True,
        use_vector: bool = True,
        use_ppr: bool = True,
        use_concepts: bool = True,
        use_maq: bool = True,
    ) -> dict[str, Any]:
        now = int(time.time() * 1000) if now_ms is None else now_ms
        excl = set(exclude_seqs or set())
        neutral_q, pressured = build_neutral_subquery(query)
        concept_q = expand_query_concepts(query) if use_concepts else query
        self_q = is_explicit_self_query(query)
        tw = parse_simple_time_window(query, now)

        weighted_queries: list[tuple[str, float]] = [(query, 1.0)]
        seen_q = {query}
        if neutral_q and neutral_q not in seen_q:
            weighted_queries.append((neutral_q, 0.90))
            seen_q.add(neutral_q)
        if use_concepts and concept_q and concept_q not in seen_q:
            weighted_queries.append((concept_q, 0.85))
            seen_q.add(concept_q)
        if use_maq:
            for sub_q in decompose_multi_aspect_query(query, max_parts=3):
                if sub_q not in seen_q:
                    weighted_queries.append((sub_q, 0.72))
                    seen_q.add(sub_q)

        rrf: dict[int, float] = {}
        sources_hit: dict[int, set[str]] = {}

        def add_ranked(items: list[tuple[int, float]], label: str, weight: float = 1.0) -> None:
            for rank, (seq, _sc) in enumerate(items, 1):
                if seq in excl:
                    continue
                rrf[seq] = rrf.get(seq, 0.0) + weight / (RRF_K + rank)
                sources_hit.setdefault(seq, set()).add(label)

        for q, w in weighted_queries:
            if use_bm25:
                add_ranked(self._fts_search(q, limit=30), "bm25", w)
            if use_vector and self.shadow.vec.ready:
                add_ranked(self.shadow.vec.search(q, top_k=30), "vector", w)
            if use_ppr:
                # 稀疏专名图轻权重补位，绝不压过精确 BM25/向量
                add_ranked(self.graph.search_ppr(q, top_k=20), "ppr", w * 0.35)

        if tw is not None:
            rows = self.store.conn.execute(
                "SELECT seq FROM episodes WHERE ts_ms >= ? AND ts_ms < ? AND state != 'quarantined' ORDER BY ts_ms DESC LIMIT 30",
                (tw[0], tw[1]),
            ).fetchall()
            add_ranked([(int(r["seq"]), 1.0) for r in rows], "time_window", 1.1)

        if not rrf:
            return {
                "candidates": [], "coverage": "empty", "pressured_query": pressured,
                "neutral_subquery": neutral_q if pressured else "", "time_window": tw,
                "awakened_seqs": [], "deflections": [],
            }

        top_pool = sorted(rrf.items(), key=lambda x: x[1], reverse=True)[:50]
        q_terms = extract_terms(neutral_q if pressured else query)
        active_suppress = self.store.active_suppress(read_scope=read_scope)

        scored: list[dict[str, Any]] = []
        awakened_seqs: list[int] = []
        deflections: list[str] = []

        for seq, rrf_sc in top_pool:
            ep = self.store.get_episode(seq)
            if not ep or ep["state"] == "quarantined":
                continue
            if not scope_allows(ep.get("scope", "private"), read_scope):
                continue
            if ep["state"] == "dormant":
                ep_terms = extract_terms(ep["text"])
                strong_cue = (len(q_terms & ep_terms) >= 2) or (tw is not None) or ("bm25" in sources_hit.get(seq, set()) and rrf_sc >= 0.015)
                if not (include_dormant or strong_cue):
                    continue

            action, deflect_msg = self._check_suppress_policy(query, ep, active_suppress)
            if action == "drop":
                continue
            if action == "deflect":
                if deflect_msg and deflect_msg not in deflections:
                    deflections.append(deflect_msg)
                continue

            final_sc = self._deterministic_rerank_score(q_terms, ep, rrf_sc, now, is_self_query=self_q)
            scored.append({
                "seq": seq,
                "score": final_sc,
                "rrf": round(rrf_sc, 6),
                "text": ep["text"],
                "actor": ep["actor"],
                "role": ep["role"],
                "ts_ms": ep["ts_ms"],
                "trust_tier": ep["trust_tier"],
                "state": ep["state"],
                "event_id": ep["event_id"],
                "channels": sorted(sources_hit.get(seq, set())),
                "expanded_neighbor": False,
                "_ep_ref": ep,
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        if apply_tau and (not scored or scored[0]["score"] < self.empty_tau):
            return {
                "candidates": [], "coverage": "empty", "pressured_query": pressured,
                "neutral_subquery": neutral_q if pressured else "", "time_window": tw,
                "awakened_seqs": [], "deflections": deflections,
            }

        # ★ 回合级去重后再截 Top-K（释放被同回合 user/assistant 成对占用的 30% 槽位）
        if turn_dedup:
            deduped_turns: list[dict[str, Any]] = []
            seen_tkeys: set[tuple] = set()
            for item in scored:
                tkey = self._turn_dedup_key(item["_ep_ref"])
                if tkey in seen_tkeys:
                    continue
                seen_tkeys.add(tkey)
                deduped_turns.append(item)
            selected = deduped_turns[:top_k]
        else:
            selected = scored[:top_k]

        for item in selected:
            item.pop("_ep_ref", None)

        if record_access:
            for item in selected:
                rec = self.retention.record_recall(item["seq"], now)
                if rec.get("reinstated"):
                    awakened_seqs.append(item["seq"])

        final_candidates = self._expand_neighbors_and_state(
            selected,
            query=query,
            expand_neighbors=expand_neighbors,
            top_k=top_k,
            read_scope=read_scope,
            excl=excl,
            active_suppress=active_suppress,
            deflections=deflections,
        )

        cov = "dormant_awakened" if awakened_seqs else "hit"
        return {
            "candidates": final_candidates,
            "coverage": cov,
            "pressured_query": pressured,
            "neutral_subquery": neutral_q if pressured else "",
            "time_window": tw,
            "awakened_seqs": awakened_seqs,
            "deflections": deflections,
        }

    def memory_trace(self, seq: int, *, radius: int = 2, read_scope: str = "private") -> dict[str, Any]:
        ep = self.store.get_episode(seq)
        if not ep or ep["state"] == "quarantined" or not scope_allows(ep.get("scope", "private"), read_scope):
            return {"found": False, "seq": seq, "context": [], "facts": []}
        ctx = self.store.get_episodes_range(max(0, seq - radius), seq + radius, read_scope=read_scope)
        ctx = [e for e in ctx if e["state"] != "quarantined"]
        facts = [
            dict(r) for r in self.store.conn.execute(
                "SELECT * FROM facts WHERE source_seq=? OR warrant_seq=? ORDER BY fid ASC", (seq, seq)
            ).fetchall()
        ]
        return {"found": True, "seq": seq, "event_id": ep["event_id"], "context": ctx, "facts": facts}
