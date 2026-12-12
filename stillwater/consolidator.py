# -*- coding: utf-8 -*-
"""M7 离线睡眠巩固与免疫引擎（CLS + Conway 自传体时间线 + autoDream 思路）。

铁律：
  - 仅在空闲/离线运行，不阻塞白天实时对话
  - 只维护 L1 派生索引与状态标签，**绝对只读 L0 原话，禁止用 LLM 改写或压缩原话**
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from collections import defaultdict
from typing import Any

from .graph_ppr import BipartiteGraphPPR
from .retention import RetentionEngine
from .segmentation import EventSegmenter
from .shadow_index import ShadowIndexer


class SleepConsolidator:
    def __init__(self, store, *, shadow: ShadowIndexer | None = None, graph: BipartiteGraphPPR | None = None, persona=None):
        self.store = store
        self.segmenter = EventSegmenter(store)
        self.shadow = shadow or ShadowIndexer(store)
        self.graph = graph or BipartiteGraphPPR(store)
        self.retention = RetentionEngine(store)
        self.persona = persona
        if hasattr(self.store, "register_derived_rebuild_hook"):
            self.store.register_derived_rebuild_hook(self.rebuild_derived_in_tx)

    def rebuild_derived_in_tx(self) -> None:
        """供底层 MemoryStore 在 C03 单事务删除内回调的派生表重算钩子（保持单向依赖）。"""
        self.segmenter.rebuild_events(manage_tx=False)
        self.shadow.rebuild_all(manage_tx=False, update_vectors=False)
        self._rebuild_timeline_periods(manage_tx=False)

    def _rebuild_timeline_periods(self, *, manage_tx: bool = True) -> int:
        """构建 Conway 自传体宏观时间脉络索引（按自然月聚合事件与高频实体，纯指针索引不写摘要）。"""
        rows = self.store.conn.execute("SELECT * FROM events ORDER BY started_at ASC").fetchall()
        by_month: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            ev = dict(r)
            dt = _dt.datetime.fromtimestamp(ev["started_at"] / 1000.0)
            by_month[dt.strftime("%Y-%m")].append(ev)

        def _apply():
            self.store.conn.execute("DELETE FROM timeline_periods")
            for ym, evs in sorted(by_month.items()):
                ent_freq: dict[str, int] = defaultdict(int)
                for ev in evs:
                    for e in json.loads(ev.get("entities_json") or "[]"):
                        ent_freq[e] += 1
                top_ents = [k for k, _ in sorted(ent_freq.items(), key=lambda x: (-x[1], x[0]))[:12]]
                self.store.conn.execute(
                    """INSERT INTO timeline_periods(period_id, label, start_ms, end_ms, event_ids_json, entities_json)
                       VALUES(?,?,?,?,?,?)""",
                    (
                        f"period_{ym}",
                        f"{ym} 阶段脉络",
                        min(e["started_at"] for e in evs),
                        max(e["ended_at"] for e in evs),
                        json.dumps([e["event_id"] for e in evs], ensure_ascii=False),
                        json.dumps(top_ents, ensure_ascii=False),
                    ),
                )
        if manage_tx:
            with self.store.conn:
                _apply()
        else:
            _apply()
        return len(by_month)

    def run_cycle(self, *, now_ms: int | None = None) -> dict[str, Any]:
        """执行一次完整且幂等的睡眠巩固周期。"""
        now = int(time.time() * 1000) if now_ms is None else now_ms
        seg = self.segmenter.rebuild_events()
        sh = self.shadow.rebuild_all()
        gr = self.graph.rebuild_graph()
        inter = self.retention.apply_mild_interference()
        dorm = self.retention.sweep_to_dormant(now_ms=now)
        periods = self._rebuild_timeline_periods()
        discovered = self.persona.discover_candidates() if self.persona is not None else []
        # 孤儿索引体检
        orphans = self.store.conn.execute(
            "SELECT COUNT(*) FROM shadow_anchors WHERE source_seq NOT IN (SELECT seq FROM episodes)"
        ).fetchone()[0]
        report = {
            "ts_ms": now,
            "events": seg["events"],
            "anchors": sh["anchors"],
            "vectors": sh["vectors"],
            "graph_edges": gr["edges"],
            "interference_demoted": inter["demoted"],
            "moved_to_dormant": dorm["moved_to_dormant"],
            "timeline_periods": periods,
            "persona_candidates_discovered": len(discovered),
            "orphan_anchors": orphans,
        }
        self.store.log_audit("sleep_consolidation", "cycle", "M7-CLS", "offline_maintenance", report)
        return report
