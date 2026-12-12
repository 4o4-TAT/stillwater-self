# -*- coding: utf-8 -*-
"""D2 证据依赖图与真理维护系统（TMS + Tarjan SCC 环路守卫 + P3/P6 候选转正 + S2 数据层二次失误隔离）。

学术依据：
  - Doyle (1979) Truth Maintenance System / Veritas-TMS (2026)
  - Evidence-Dependent Belief Revision & Tarjan SCC Cycle Guarding (Dec 2026)
  - A-MemGuard (arXiv:2510.02373, 2025)

核心守则（严格保人味与主体性）：
  - S2 二次失误隔离**只作用于后台错误派生数据**，绝不打断、改写或冷却她正常的对话表达！
  - Tarjan SCC 物理拦截自支撑/互支撑循环论证闭环（斩断 P10↔O12 自噬环）。
"""
from __future__ import annotations

import time
from collections import defaultdict
from typing import Any

from .segmentation import extract_terms


def tarjan_scc(adj: dict[str, set[str]]) -> list[list[str]]:
    """标准 Tarjan 强连通分量算法：任何大小 >= 2 的 SCC 或自环均为非法循环论证。"""
    index_counter = [0]
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    sccs: list[list[str]] = []

    nodes = set(adj.keys())
    for targets in adj.values():
        nodes |= targets

    def strongconnect(v: str) -> None:
        indices[v] = index_counter[0]
        lowlink[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack.add(v)

        for w in adj.get(v, ()):
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])

        if lowlink[v] == indices[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            sccs.append(comp)

    for n in sorted(nodes):
        if n not in indices:
            strongconnect(n)
    return sccs


class ProvenanceDAG:
    """证据依赖 DAG 管理器：防循环论证、做原话保真校验、候选双源转正、后台坏数据二次隔离。"""

    def __init__(self, store):
        self.store = store

    def _load_adj(self) -> dict[str, set[str]]:
        adj: dict[str, set[str]] = defaultdict(set)
        rows = self.store.conn.execute("SELECT claim_node, support_node FROM evidence_links").fetchall()
        for r in rows:
            adj[r["claim_node"]].add(r["support_node"])
        return adj

    def find_cycles(self) -> list[list[str]]:
        adj = self._load_adj()
        cycles: list[list[str]] = []
        for comp in tarjan_scc(adj):
            if len(comp) >= 2:
                cycles.append(sorted(comp))
            elif len(comp) == 1 and comp[0] in adj.get(comp[0], set()):
                cycles.append(comp)
        return cycles

    def add_evidence_link(self, claim_node: str, support_node: str, support_type: str = "derived") -> dict[str, Any]:
        """写入前做 Tarjan SCC 环路守卫：若会产生自环或循环论证，立即拒收。"""
        if claim_node == support_node:
            self.store.log_audit("tms_cycle_reject", claim_node, "D2-SCC", f"禁止自支撑环 {claim_node}->{support_node}")
            return {"ok": False, "rule": "D2-SCC", "reason": "禁止自支撑循环论证"}
        adj = self._load_adj()
        adj[claim_node].add(support_node)
        for comp in tarjan_scc(adj):
            if len(comp) >= 2 and claim_node in comp and support_node in comp:
                self.store.log_audit("tms_cycle_reject", claim_node, "D2-SCC", f"检测到循环论证 SCC: {sorted(comp)}")
                return {"ok": False, "rule": "D2-SCC", "reason": f"检测到循环论证闭环: {sorted(comp)}"}
        self.store.conn.execute(
            "INSERT OR REPLACE INTO evidence_links(claim_node, support_node, support_type, created_at) VALUES(?,?,?,?)",
            (claim_node, support_node, support_type, int(time.time() * 1000)),
        )
        self.store.conn.commit()
        return {"ok": True, "claim_node": claim_node, "support_node": support_node}

    def verify_extraction_fidelity(self, value: str, source_seq: int, *, min_overlap: float = 0.25) -> tuple[bool, float]:
        """P3 抽取失真确定性核验：候选抽取内容的核心词必须能在原话 span 里找到依据。"""
        ep = self.store.get_episode(source_seq)
        if not ep:
            return False, 0.0
        v_terms = extract_terms(value)
        e_terms = extract_terms(ep["text"])
        if not v_terms:
            return False, 0.0
        overlap = len(v_terms & e_terms) / len(v_terms)
        return overlap >= min_overlap, round(overlap, 4)

    def submit_provisional_fact(
        self,
        *,
        subject: str,
        attr: str,
        value: str,
        seq: int,
        actor: str = "user",
        min_overlap: float = 0.25,
    ) -> dict[str, Any]:
        """P3/P6 候选区写入：先核验原话词覆盖，低覆盖拒收；通过者入 provisional 等第二独立来源或本人确认转正。"""
        ok_span, ov = self.verify_extraction_fidelity(value, seq, min_overlap=min_overlap)
        if not ok_span:
            self.store.log_audit("p3_extract_reject", str(seq), "P3-FIDELITY", f"抽取词覆盖过低({ov})")
            return {"committed": False, "rule": "P3-FIDELITY", "overlap": ov, "reason": "候选抽取与原话偏差过大"}
        res = self.store.put_fact(
            subject=subject, attr=attr, value=value, seq=seq, actor=actor, provisional=True
        )
        res["overlap"] = ov
        return res

    def corroborate_and_promote(self, fid: int, *, second_seq: int | None = None, owner_confirmed: bool = False) -> dict[str, Any]:
        """P1/P6 候选转正：必须具备“第二个独立 source_seq”或“owner/用户显式确认”。"""
        row = self.store.conn.execute("SELECT * FROM facts WHERE fid=?", (fid,)).fetchone()
        if not row:
            return {"promoted": False, "reason": "未找到事实"}
        if row["status"] != "provisional":
            return {"promoted": False, "reason": f"当前状态为 {row['status']}，无需转正"}
        has_second = second_seq is not None and int(second_seq) != int(row["source_seq"])
        if not (has_second or owner_confirmed):
            return {"promoted": False, "reason": "单条候选不可自升格，需第二独立来源或用户确认"}
        if has_second:
            lnk = self.add_evidence_link(f"fact:{fid}", f"ep:{second_seq}", "second_source")
            if not lnk["ok"]:
                return {"promoted": False, "reason": lnk["reason"]}
        with self.store.conn:
            # 顶替同 fkey 旧 active
            now = int(time.time() * 1000)
            self.store.conn.execute(
                "UPDATE facts SET status='superseded', t_valid_to=?, t_invalidated_at=?, warrant_seq=? WHERE fkey=? AND status='active' AND fid!=?",
                (now, now, second_seq or row["source_seq"], row["fkey"], fid),
            )
            self.store.conn.execute("UPDATE facts SET status='active' WHERE fid=?", (fid,))
        return {"promoted": True, "fid": fid, "by": "owner_confirmed" if owner_confirmed else f"second_seq:{second_seq}"}

    def record_factual_strike(self, fid: int, *, warrant_seq: int, reason: str = "contradicted_by_evidence") -> dict[str, Any]:
        """S2 数据层复利污染隔离（仅操作后台坏派生数据，绝不触碰模型对话表达）：
        - 第 1 次被客观证伪：error_strikes=1（记档降权，不参与巩固）
        - 第 2 次再犯（error_strikes>=2）：自动将本条及下游派生 fact 后台隔离为 quarantined（可撤销）
        """
        row = self.store.conn.execute("SELECT * FROM facts WHERE fid=?", (fid,)).fetchone()
        if not row:
            return {"ok": False, "reason": "未找到事实"}
        strikes = int(row["error_strikes"] or 0) + 1
        cascaded: list[int] = []
        with self.store.conn:
            if strikes >= 2:
                self.store.conn.execute(
                    "UPDATE facts SET error_strikes=?, status='quarantined', warrant_seq=? WHERE fid=?",
                    (strikes, warrant_seq, fid),
                )
                # 级联隔离下游依赖此坏事实的派生条目
                to_visit = [f"fact:{fid}"]
                visited = set(to_visit)
                while to_visit:
                    cur = to_visit.pop(0)
                    for r in self.store.conn.execute(
                        "SELECT claim_node FROM evidence_links WHERE support_node=?", (cur,)
                    ).fetchall():
                        cn = r["claim_node"]
                        if cn not in visited:
                            visited.add(cn)
                            to_visit.append(cn)
                            if cn.startswith("fact:"):
                                dfid = int(cn.split(":", 1)[1])
                                self.store.conn.execute("UPDATE facts SET status='quarantined' WHERE fid=?", (dfid,))
                                cascaded.append(dfid)
            else:
                self.store.conn.execute(
                    "UPDATE facts SET error_strikes=?, warrant_seq=? WHERE fid=?",
                    (strikes, warrant_seq, fid),
                )
        action = "quarantined_cascade" if strikes >= 2 else "demoted_once"
        self.store.log_audit("s2_data_strike", f"fact:{fid}", "S2-DATA-ONLY", reason, {"strikes": strikes, "action": action, "cascaded": cascaded})
        return {"ok": True, "fid": fid, "strikes": strikes, "action": action, "cascaded_fids": cascaded}
