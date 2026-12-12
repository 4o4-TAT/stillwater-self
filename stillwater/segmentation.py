# -*- coding: utf-8 -*-
"""M1 事件边界切分与编码（Event Segmentation Theory, Zacks et al., 2007）。

纯确定性、零 LLM 调用：
  - 时间断层：相邻两轮超过 GAP_MS（默认 30 分钟）即切分新事件
  - 频道切换：conv 变更即切分
  - 话题突变：与当前事件词袋 Jaccard 重合 < TOPIC_JACCARD_MIN 且事件已满最小轮数即切分
  - 上限保护：单事件最多 MAX_TURNS 轮
只写 L1 events 表与 episodes.event_id 外键，绝不改写原话。
"""
from __future__ import annotations

import json
import re
from typing import Any

GAP_MS = 30 * 60 * 1000
MIN_TURNS_BEFORE_TOPIC_SPLIT = 3
MAX_TURNS_PER_EVENT = 20
TOPIC_JACCARD_MIN = 0.08

TOKEN_RE = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9_\.\-]{2,}")
STOP_WORDS = {"我们", "你们", "他们", "这个", "那个", "什么", "怎么", "因为", "所以", "但是", "然后", "就是", "可以", "没有", "已经", "觉得", "一下", "其实"}


def extract_terms(text: str) -> set[str]:
    out: set[str] = set()
    for m in TOKEN_RE.finditer(text or ""):
        w = m.group(0).lower()
        if w.isascii():
            out.add(w)
        else:
            if 2 <= len(w) <= 6 and w not in STOP_WORDS:
                out.add(w)
            for i in range(len(w) - 1):
                bg = w[i:i + 2]
                if bg not in STOP_WORDS:
                    out.add(bg)
    return out


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class EventSegmenter:
    def __init__(self, store, *, gap_ms: int = GAP_MS, max_turns: int = MAX_TURNS_PER_EVENT):
        self.store = store
        self.gap_ms = gap_ms
        self.max_turns = max_turns

    def rebuild_events(self, *, manage_tx: bool = True) -> dict[str, int]:
        rows = self.store.conn.execute(
            "SELECT seq, ts_ms, conv, text FROM episodes ORDER BY seq ASC"
        ).fetchall()
        if not rows:
            if manage_tx:
                with self.store.conn:
                    self.store.conn.execute("DELETE FROM events")
            else:
                self.store.conn.execute("DELETE FROM events")
            return {"events": 0, "episodes": 0}

        buckets: list[list[dict[str, Any]]] = []
        cur: list[dict[str, Any]] = []
        cur_terms: set[str] = set()

        for r in rows:
            item = dict(r)
            terms = extract_terms(item["text"])
            should_split = False
            if cur:
                prev = cur[-1]
                if item["conv"] != prev["conv"]:
                    should_split = True
                elif (item["ts_ms"] - prev["ts_ms"]) > self.gap_ms:
                    should_split = True
                elif len(cur) >= self.max_turns:
                    should_split = True
                elif len(cur) >= MIN_TURNS_BEFORE_TOPIC_SPLIT and terms and cur_terms:
                    if jaccard(terms, cur_terms) < TOPIC_JACCARD_MIN:
                        should_split = True
            if should_split:
                buckets.append(cur)
                cur = []
                cur_terms = set()
            cur.append(item)
            cur_terms |= terms
        if cur:
            buckets.append(cur)

        def _apply():
            self.store.conn.execute("DELETE FROM events")
            for idx, group in enumerate(buckets, 1):
                eid = f"ev_{idx:05d}"
                all_terms: dict[str, int] = {}
                for g in group:
                    for t in extract_terms(g["text"]):
                        all_terms[t] = all_terms.get(t, 0) + 1
                top_terms = [k for k, _ in sorted(all_terms.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]
                self.store.conn.execute(
                    """INSERT INTO events(event_id, conv, start_seq, end_seq, started_at, ended_at,
                       entities_json, topic_keys) VALUES(?,?,?,?,?,?,?,?)""",
                    (eid, group[0]["conv"], group[0]["seq"], group[-1]["seq"],
                     group[0]["ts_ms"], group[-1]["ts_ms"],
                     json.dumps(top_terms, ensure_ascii=False), " ".join(top_terms)),
                )
                for g in group:
                    self.store.conn.execute("UPDATE episodes SET event_id=? WHERE seq=?", (eid, g["seq"]))
        if manage_tx:
            with self.store.conn:
                _apply()
        else:
            _apply()
        return {"events": len(buckets), "episodes": len(rows)}
