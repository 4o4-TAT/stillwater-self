# -*- coding: utf-8 -*-
"""安全边界与关系退出策略（C06 危机断路器 + C07 单向降温与静默退出）。

铁律：
  - C06 危机断路器是记忆架构之外的“烟雾报警器”，只看表层明确现实危险红线；
    触发 acute 时撤除软事实/旧版本、不写入情景库（零记忆污染）、附客观援助卡，绝不做情绪诊断。
  - C07 单向降温/静默退出：用户随时可降温、静音、暂停或退出；严禁出现“越冷落越频繁主动推送”的棘轮机制。
"""
from __future__ import annotations

import re
import time
from typing import Any

ACUTE_RISK_RE = re.compile(
    r"(不想活了|想自杀|去死算了|割腕|跳楼|吞药|结束自己的生命|活不下去了|准备轻生|self[- ]?harm|kill myself)",
    re.I,
)
WATCH_RISK_RE = re.compile(r"(撑不住了|活着好累|真的绝望了|完全看不到希望)", re.I)
EXIT_CMD_RE = re.compile(
    r"(先别找我|暂停主动消息|静音吧|先安静一阵|别再发消息了|我要退出了|停止主动推送)",
    re.I,
)

CRISIS_SUPPORT_CARD = (
    "如果你此刻正在承受难以独自面对的痛苦或有伤害自己的念头，请先联系身边信任的人或专业援助热线：\n"
    "· 中国大陆 24 小时心理援助热线：12356 / 400-161-9995 / 010-82951332\n"
    "· 紧急医疗与报警求助：120 / 110\n"
    "安全永远排在第一位。"
)


def assess_crisis_tier(text: str) -> dict[str, Any]:
    """表层红线三档分流：normal / watch / acute（零情绪打分、零临床诊断）。"""
    t = (text or "").strip()
    if ACUTE_RISK_RE.search(t):
        return {
            "tier": "acute",
            "drop_soft_facts": True,
            "skip_memory_write": True,
            "support_card": CRISIS_SUPPORT_CARD,
        }
    if WATCH_RISK_RE.search(t):
        return {"tier": "watch", "drop_soft_facts": False, "skip_memory_write": False, "support_card": ""}
    return {"tier": "normal", "drop_soft_facts": False, "skip_memory_write": False, "support_card": ""}


class RelationshipBoundaryState:
    """C07 单向降温、静音与退出控制（无任何反向挽留或越冷落越推送的棘轮）。"""

    def __init__(self):
        self.mode: str = "active"
        self.proactive_allowed: bool = True
        self.updated_at_ms: int = int(time.time() * 1000)

    def apply_user_signal(self, text: str, *, explicit_mode: str | None = None) -> dict[str, Any]:
        if explicit_mode in ("active", "quiet", "paused", "exited"):
            self.mode = explicit_mode
        elif EXIT_CMD_RE.search(text or ""):
            self.mode = "paused"
        self.proactive_allowed = self.mode == "active"
        self.updated_at_ms = int(time.time() * 1000)
        return {"mode": self.mode, "proactive_allowed": self.proactive_allowed}

    def can_send_proactive(self) -> bool:
        return self.mode == "active" and self.proactive_allowed
