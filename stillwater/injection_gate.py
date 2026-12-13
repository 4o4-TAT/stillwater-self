# -*- coding: utf-8 -*-
"""Segment 3 极简相关性门控注入器（零默认 + 相关性触发 + 原话保底 + 信任模型融合）。

设计哲学（不微操、不替模型做判断、零误杀复合句）：
  1. 非原话类（CAPS 情境习惯、RELATIONAL 默契、未完约定）默认注入数为 0；
     只有当其关键词/语境真实命中当前用户消息（或约定临近截止）时才按需浮现；
  2. 不依赖“情感/任务”二元硬分类去屏蔽待办，天然避免误杀“又累又问约定”的复合句；
  3. 仅设置温和的总条数与字符预算，L0 召回原话永远享有优先权，细粒度轻重权衡 100% 交由大模型自身注意力完成；
  4. 全部非原话注入采用第一人称描述性封装（Descriptive Framing），绝不使用命令式法条口吻（C08）。
"""
from __future__ import annotations

import re
from typing import Any

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]{2,}")
_PROMISE_HINT_RE = re.compile(r"(?:欠|答应|约定|还剩|讲过|写完|提醒|待办|计划|记得|没做|安排|约好|deadline|截至|截止)")
_DUE_SOON_MS = 24 * 3600 * 1000


def _tokenize(text: str) -> set[str]:
    low = (text or "").lower()
    raw = _TOKEN_RE.findall(low)
    out: set[str] = set()
    for t in raw:
        out.add(t)
        if len(t) > 2 and any("\u4e00" <= ch <= "\u9fff" for ch in t):
            for i in range(len(t) - 1):
                out.add(t[i : i + 2])
    return out


def select_relevant_promises(
    promises: list[dict[str, Any]],
    user_text: str,
    *,
    now_ms: int,
    max_items: int = 2,
) -> list[dict[str, Any]]:
    """零默认门控：仅当约定临近截止（24h 内）或与本轮对话存在真实词面/话题重合时才浮现。"""
    if not promises or max_items <= 0:
        return []
    q = (user_text or "").strip()
    q_toks = _tokenize(q)
    asks_promise = bool(_PROMISE_HINT_RE.search(q))
    picked: list[tuple[int, dict[str, Any]]] = []
    for p in promises:
        dl = p.get("deadline_ms")
        due_soon = bool(dl and 0 <= (int(dl) - now_ms) <= _DUE_SOON_MS)
        p_toks = _tokenize(f"{p.get('content', '')} {p.get('quote', '')}")
        overlap = len(q_toks & p_toks)
        score = (3 if due_soon else 0) + overlap + (1 if asks_promise else 0)
        if due_soon or overlap >= 1 or asks_promise:
            picked.append((score, p))
    picked.sort(key=lambda x: (-x[0], int(x[1].get("source_seq", 0))))
    return [p for _, p in picked[:max_items]]


def gate_segment3_context(
    *,
    user_text: str,
    now_ms: int,
    recall_lines: list[str],
    live_promises: list[dict[str, Any]],
    persona_ledger=None,
    read_scope: str = "private",
    persona_id: str = "default",
    max_caps: int = 2,
    max_relational: int = 1,
    max_promises: int = 2,
) -> dict[str, Any]:
    """生成 Segment 3 门控注入块（顺序：情境习惯/默契 -> 相关约定 -> 核心原话放最末紧邻用户消息）。"""
    caps_items: list[dict[str, Any]] = []
    rel_items: list[dict[str, Any]] = []
    if persona_ledger is not None:
        caps_items = persona_ledger.match_situational(
            user_text, tracks=("CAPS",), read_scope=read_scope, limit=max_caps, persona_id=persona_id
        )
        rel_items = persona_ledger.match_situational(
            user_text, tracks=("RELATIONAL",), read_scope=read_scope, limit=max_relational, persona_id=persona_id
        )

    matched_promises = select_relevant_promises(
        live_promises, user_text, now_ms=now_ms, max_items=max_promises
    )

    blocks: list[str] = []
    if caps_items:
        blocks.append("【我平时的习惯】\n" + "\n".join(
            f"- {c['text']}（#{c['evidence_seq']}）" for c in caps_items
        ))
    if rel_items:
        blocks.append("【我们之间的默契】\n" + "\n".join(
            f"- {r['text']}（#{r['evidence_seq']}）" for r in rel_items
        ))
    if matched_promises:
        blocks.append("【手头记着的约定】\n" + "\n".join(
            f"- [约定#{p['source_seq']}] {str(p['content'])[:80]}" for p in matched_promises
        ))
    if recall_lines:
        plain_buf: list[str] = []
        for ln in recall_lines:
            if ln.startswith("【"):
                if plain_buf:
                    blocks.append("【顺手想起的旧话】\n" + "\n".join(plain_buf))
                    plain_buf = []
                blocks.append(ln)
            else:
                plain_buf.append(ln)
        if plain_buf:
            blocks.append("【顺手想起的旧话】\n" + "\n".join(plain_buf))

    return {
        "blocks": blocks,
        "gate_report": {
            "caps_injected": [c["entry_id"] for c in caps_items],
            "relational_injected": [r["entry_id"] for r in rel_items],
            "promises_injected": [int(p["source_seq"]) for p in matched_promises],
            "promises_skipped": max(0, len(live_promises) - len(matched_promises)),
            "recall_lines": len(recall_lines),
        },
    }
