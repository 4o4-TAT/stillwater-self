# -*- coding: utf-8 -*-
"""KV-Cache 友好的三段式零压缩上下文编译器（Prompt Caching 降本 6–10× / TTFT 提速 5–8×）。

核心原理（DeepSeek / OpenAI / Anthropic Prefix Caching）：
  推理集群对 Prompt 从第 1 个字节开始算前缀哈希。旧版 inject.py 把每秒变化的 now_line()
  和每轮变化的召回文本放在 System 第 1 行，导致后面 44,000+ 字符的近端对话和人设契约每轮
  KV Cache 0% 命中、100% 重算。

本编译器严格把消息列表拆成三段：
  [段 1 · 静态可缓存前缀（role=system，跨轮字节 100% 不变，仅人设/硬事实版本变更时刷新）]
      基础角色卡 + 已确认 CONTRACT/PORTRAIT 视图 + 叙事身份里程碑原话指针 + 长期硬事实/禁忌
  [段 2 · 稳态只追加近端历史（role=user/assistant，绝不在中间插删，保证 95%+ 增量前缀命中）]
      近端逐字对话原话（clipped == 0）
  [段 3 · 动态每轮尾注（放最末尾，唯一每轮新算的 600–1200 字）]
      当前时间 + 本轮精排召回原话（高分近尾抵消中间迷失）+ 按需温润锚定 + 当前用户消息
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import time
from typing import Any, Sequence

from .gentle_anchor import build_gentle_slots, should_emit_anchor
from .injection_gate import gate_segment3_context
from .metamemory import assemble_context


def _sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def build_static_prefix(
    store,
    persona_ledger=None,
    *,
    base_role_card: str = "",
    read_scope: str = "private",
    persona_id: str = "default",
    include_hard_facts: bool = True,
) -> tuple[str, str]:
    """生成 100% 确定性、不含时间戳/随机数的静态可缓存前缀（返回 text, sha256_16）。"""
    blocks: list[str] = []
    if base_role_card.strip():
        blocks.append(base_role_card.strip())

    if persona_ledger is not None:
        contracts = persona_ledger.active_view(track="CONTRACT", read_scope=read_scope, persona_id=persona_id)
        portraits = persona_ledger.active_view(track="PORTRAIT", read_scope=read_scope, persona_id=persona_id)
        milestones = persona_ledger.active_milestones(read_scope=read_scope, limit=6, persona_id=persona_id)
        if contracts:
            blocks.append("【我们之间认定的底线】\n" + "\n".join(
                f"- {c['text']}（来源#{c['evidence_seq']}）" for c in contracts
            ))
        if portraits:
            blocks.append("【我自己的样子】\n" + "\n".join(
                f"- {p['text']}（来源#{p['evidence_seq']}）" for p in portraits
            ))
        if milestones:
            ml_lines = []
            for m in milestones:
                ep = store.get_episode(m["source_seq"])
                quote = ep["text"] if ep else ""
                ml_lines.append(f"- {m['title']}（#{m['source_seq']}）：{quote}")
            blocks.append("【共同经历脉络】\n" + "\n".join(ml_lines))

    if include_hard_facts:
        hard_facts = store.active_facts(hard_only=True, read_scope=read_scope)[:10]
        if hard_facts:
            hard_facts = sorted(hard_facts, key=lambda f: int(f["fid"]))
            blocks.append("【记在心上的事】\n" + "\n".join(
                f"- {f['subject']}·{f['attr']}：{f['value']}（#{f['source_seq']}）" for f in hard_facts
            ))

    text = "\n\n".join(blocks).strip()
    return text, _sha16(text)


def compile_turn_messages(
    *,
    store,
    retriever,
    user_text: str,
    near_turns: Sequence[dict[str, str]],
    persona_ledger=None,
    base_role_card: str = "",
    read_scope: str = "private",
    persona_id: str = "default",
    include_hard_facts: bool = True,
    now_ms: int | None = None,
    turns_since_last_anchor: int = 0,
    post_compaction: bool = False,
    session_resume: bool = False,
    topic_switched: bool = False,
    top_k: int = 5,
    exclude_seqs: set[int] | None = None,
    recent_self_texts: list[str] | None = None,
) -> dict[str, Any]:
    """三段式零压缩编译，输出 OpenAI/DeepSeek 兼容 messages[] 与缓存/元记忆指标。"""
    now = int(time.time() * 1000) if now_ms is None else now_ms

    static_text, prefix_hash = build_static_prefix(
        store,
        persona_ledger,
        base_role_card=base_role_card,
        read_scope=read_scope,
        persona_id=persona_id,
        include_hard_facts=include_hard_facts,
    )
    messages: list[dict[str, str]] = []
    if static_text:
        messages.append({"role": "system", "content": static_text})

    near_chars = 0
    for t in near_turns or ():
        role = "user" if str(t.get("role", "user")).lower() in ("user", "him", "owner") else "assistant"
        body = str(t.get("content") or t.get("text") or "")
        near_chars += len(body)
        messages.append({"role": role, "content": body})

    near_texts = [str(t.get("content") or t.get("text") or "") for t in (near_turns or ())]
    assembled = assemble_context(
        store, retriever, user_text,
        top_k=top_k, read_scope=read_scope,
        exclude_seqs=exclude_seqs, recent_self_texts=recent_self_texts,
        near_texts=near_texts, now_ms=now,
    )
    dt_str = _dt.datetime.fromtimestamp(now / 1000.0).strftime("%Y-%m-%d %H:%M")
    dyn_parts = [f"【当前时间】{dt_str}"]

    emit_anchor, anchor_reason = should_emit_anchor(
        turns_since_last=turns_since_last_anchor,
        user_text=user_text,
        post_compaction=post_compaction,
        session_resume=session_resume,
        topic_switched=topic_switched,
    )
    anchor_slot_ids: list[str] = []
    if emit_anchor:
        l1_texts = [c["text"] for c in (persona_ledger.active_view(track="CONTRACT", read_scope=read_scope, persona_id=persona_id) if persona_ledger else [])]
        promises = store.live_promises(read_scope=read_scope)
        slots = build_gentle_slots(l1_contracts=l1_texts, active_goals=promises, user_text=user_text, now_ms=now)
        for s in slots:
            dyn_parts.append(s["text"])
            anchor_slot_ids.append(s["slot_id"])

    hard_prefixes = tuple(f"[{f['source_seq']}] " for f in store.active_facts(hard_only=True, read_scope=read_scope))
    dyn_recall_lines = [
        ln for ln in assembled["lines"]
        if (not hard_prefixes or not ln.startswith(hard_prefixes)) and not ln.startswith("[约定#")
    ]
    gated = gate_segment3_context(
        user_text=user_text,
        now_ms=now,
        recall_lines=dyn_recall_lines,
        live_promises=store.live_promises(read_scope=read_scope),
        persona_ledger=persona_ledger,
        read_scope=read_scope,
        persona_id=persona_id,
    )
    dyn_parts.extend(gated["blocks"])

    dynamic_tail = "\n\n".join(dyn_parts)
    messages.append({"role": "system", "content": dynamic_tail})
    messages.append({"role": "user", "content": user_text})

    cacheable_chars = len(static_text) + near_chars
    dynamic_chars = len(dynamic_tail) + len(user_text)
    total_chars = max(1, cacheable_chars + dynamic_chars)

    mm = dict(assembled["metamemory"])
    mm["injection_gate"] = gated["gate_report"]
    return {
        "messages": messages,
        "static_prefix_text": static_text,
        "dynamic_tail_text": dynamic_tail,
        "cache_metrics": {
            "static_prefix_hash": prefix_hash,
            "static_prefix_chars": len(static_text),
            "near_history_chars": near_chars,
            "dynamic_tail_chars": dynamic_chars,
            "cacheable_ratio": round(cacheable_chars / total_chars, 4),
            "anchor_emitted": emit_anchor,
            "anchor_reason": anchor_reason,
            "anchor_slots": anchor_slot_ids,
        },
        "metamemory": mm,
    }
