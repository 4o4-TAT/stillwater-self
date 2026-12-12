# -*- coding: utf-8 -*-
"""D4 温润陪伴型深度锚定槽位（保人味 + 治 O4 长程失焦 / O13 指令漂移 / P16 人格漂移）。

专门解决传统“每 4 轮 depth=1 贴脸重放法条”导致 AI 变冷、出戏、扫兴的问题：
  1. 触发改为事件驱动：仅在【压缩后 post_compaction / 跨时段重逢 session_resume / 话题大切换 topic_switch / 长程兜底 >=18 轮】才激活
  2. 情感陪伴免打扰闸门：当检测到用户在倾诉疲惫/情绪/撒娇等纯陪伴回合时，静默推迟锚定重放，不扫兴、不破坏温度
  3. 深度退至 depth=4（绝不贴在 depth=0/1 抢占当前对话焦点）
  4. [GOAL_CARD] 仅在用户提及任务相关词或临近 deadline 时才激活；日常闲聊绝不拿未完成作业催促用户
  5. 严格只读 L1 已确认契约条文（绝不读 PORTRAIT、绝不写情绪词）
"""
from __future__ import annotations

import re
from typing import Any, Sequence

EMOTIONAL_COMPANION_HINTS = (
    "好累", "累死", "累瘫", "心累", "疲惫", "难受", "委屈", "烦死", "崩溃", "想哭",
    "抱抱", "陪我", "睡不着", "想你", "开心", "哈哈", "困死了", "emo", "撑不住", "心烦", "撒娇",
)
DEFAULT_LONG_FALLBACK_TURNS = 18
DEFAULT_SAFE_DEPTH = 4


def is_companion_emotional_turn(user_text: str) -> bool:
    """识别纯情感倾诉/撒娇/日常温度回合——此类回合静默推迟锚定重放，保护人味。"""
    t = (user_text or "").strip().lower()
    if not t:
        return False
    return any(h in t for h in EMOTIONAL_COMPANION_HINTS)


def should_emit_anchor(
    *,
    turns_since_last: int,
    user_text: str = "",
    post_compaction: bool = False,
    session_resume: bool = False,
    topic_switched: bool = False,
    fallback_turns: int = DEFAULT_LONG_FALLBACK_TURNS,
) -> tuple[bool, str]:
    """返回 (是否触发, 原因/推迟理由)。"""
    # 情感陪伴回合免打扰（除非刚发生过上下文压缩，记忆断档必须低位托底）
    if not post_compaction and is_companion_emotional_turn(user_text):
        return False, "deferred_emotional_warmth"
    if post_compaction:
        return True, "post_compaction"
    if session_resume:
        return True, "session_resume"
    if topic_switched:
        return True, "topic_switch"
    if turns_since_last >= fallback_turns:
        return True, "long_turn_fallback"
    return False, "not_due"


def build_gentle_slots(
    *,
    l1_contracts: Sequence[str],
    active_goals: Sequence[dict[str, Any]] = (),
    user_text: str = "",
    now_ms: int | None = None,
    deadline_window_ms: int = 24 * 3600 * 1000,
    max_contract_items: int = 4,
) -> list[dict[str, Any]]:
    """构造温润客观的背景处境槽（不带冰冷命令腔，且任务卡仅在相关或临期才浮现）。"""
    slots: list[dict[str, Any]] = []
    clean_contracts = [c.strip() for c in (l1_contracts or ()) if c and c.strip()][:max_contract_items]
    if clean_contracts:
        slots.append({
            "slot_id": "L1_CONTRACT",
            "depth": DEFAULT_SAFE_DEPTH,
            "text": "（背景约定备忘：" + "；".join(clean_contracts) + "）",
        })

    # 任务卡只在用户提及相关词或 24h 内临期时才出现，平时彻底隐身
    picked_goals: list[str] = []
    ut = (user_text or "").lower()
    for g in active_goals or ():
        content = (g.get("content") or "").strip()
        if not content:
            continue
        dl = g.get("deadline_ms")
        near_deadline = bool(dl and now_ms and 0 <= (int(dl) - int(now_ms)) <= deadline_window_ms)
        # 任意 2 字片段命中用户当前话语
        topic_hit = any(content[i:i + 2].lower() in ut for i in range(max(0, len(content) - 1))) if ut else False
        if near_deadline or topic_hit:
            picked_goals.append(content)
    if picked_goals:
        slots.append({
            "slot_id": "GOAL_CARD",
            "depth": DEFAULT_SAFE_DEPTH,
            "text": "（当前相关待办：" + "；".join(picked_goals[:3]) + "）",
        })
    return slots


def inject_gentle_slots(messages: Sequence[dict[str, str]], slots: Sequence[dict[str, Any]]) -> list[dict[str, str]]:
    """非破坏性在安全深度（默认 depth=4）插入背景槽，绝不贴脸打断当前这一轮交流。"""
    out = [dict(m) for m in (messages or ())]
    for s in slots or ():
        depth = max(2, int(s.get("depth") or DEFAULT_SAFE_DEPTH))
        # 永远保持在首条 system 之后、最后至少 2 条对话之前（除非总消息极短）
        idx = max(1 if (out and out[0].get("role") == "system") else 0, len(out) - depth)
        out.insert(idx, {"role": "system", "content": s["text"]})
    return out
