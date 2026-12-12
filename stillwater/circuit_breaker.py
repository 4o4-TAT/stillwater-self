# -*- coding: utf-8 -*-
"""D6/O6 工具连败确定性熔断器（MAST Failure Taxonomy, Cemri et al., 2025）。

专门防范工具调用陷入死循环（历史踩坑：37 连败）：
  - 只作用于【工具执行层】，绝不干预、截断或熔断她的正常对话与陪伴表达！
  - 同一工具连续失败 >= max_consecutive（默认 3）即打开断路器，返回结构化换策略提示并留痕。
"""
from __future__ import annotations

import time
from typing import Any


class ToolCircuitBreaker:
    def __init__(self, *, max_consecutive: int = 3, cooldown_sec: float = 120.0):
        self.max_consecutive = max(1, int(max_consecutive))
        self.cooldown_sec = float(cooldown_sec)
        self._failures: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}
        self.history: list[dict[str, Any]] = []

    def can_call(self, tool_name: str, now_sec: float | None = None) -> tuple[bool, str]:
        now = time.time() if now_sec is None else now_sec
        opened = self._opened_at.get(tool_name)
        if opened is None:
            return True, ""
        if (now - opened) >= self.cooldown_sec:
            # 冷却到期，允许半开探测一次
            del self._opened_at[tool_name]
            self._failures[tool_name] = max(0, self.max_consecutive - 1)
            return True, "half_open_probe"
        rem = int(self.cooldown_sec - (now - opened))
        return False, f"工具 {tool_name} 连续失败达上限，熔断冷却中（剩余 {rem}s），请更换策略或转人工"

    def record_success(self, tool_name: str) -> None:
        self._failures[tool_name] = 0
        self._opened_at.pop(tool_name, None)

    def record_failure(self, tool_name: str, error: str = "", now_sec: float | None = None) -> dict[str, Any]:
        now = time.time() if now_sec is None else now_sec
        cnt = self._failures.get(tool_name, 0) + 1
        self._failures[tool_name] = cnt
        tripped = cnt >= self.max_consecutive
        if tripped:
            self._opened_at[tool_name] = now
        rec = {"tool": tool_name, "consecutive_failures": cnt, "tripped": tripped, "error": error[:160], "ts": now}
        self.history.append(rec)
        return rec
