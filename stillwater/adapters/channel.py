# -*- coding: utf-8 -*-
"""通用 IM / Bot 通道适配协议（QQ / Discord / Telegram / 飞书 / Slack 等）。"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ..engine import StillwaterEngine


@dataclass(frozen=True)
class TurnEvent:
    """跨平台标准对话事件：任何聊天渠道只需把原始消息映射到本结构即可接入 Stillwater。"""

    text: str
    role: str = "user"  # "user" | "assistant" | "third_party"
    actor: str = ""
    conv_id: str = "default"
    scope: str = "private"  # "private" | "group:<id>" | "public"
    ts_ms: int = field(default_factory=lambda: int(time.time() * 1000))
    seq: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class ChannelAdapter:
    """将任意 IM 通道事件流连接到 StillwaterEngine，自动分配单调递增 seq 与隔离作用域。"""

    def __init__(self, engine: StillwaterEngine, *, default_scope: str = "private"):
        self.engine = engine
        self.default_scope = default_scope

    def _next_seq(self) -> int:
        row = self.engine.store.conn.execute("SELECT COALESCE(MAX(seq), 0) FROM episodes").fetchone()
        return int(row[0]) + 1

    def on_message(self, event: TurnEvent) -> dict[str, Any]:
        seq = event.seq if event.seq is not None else self._next_seq()
        scope = event.scope or self.default_scope
        actor = event.actor or event.role
        return self.engine.ingest(
            seq=seq,
            text=event.text,
            role=event.role,
            actor=actor,
            conv=event.conv_id,
            scope=scope,
            ts_ms=event.ts_ms,
        )

    def build_reply_context(
        self,
        event: TurnEvent,
        *,
        near_turns: list[dict[str, str]] | None = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        scope = event.scope or self.default_scope
        return self.engine.compile_turn(
            user_text=event.text,
            near_turns=near_turns,
            read_scope=scope,
            top_k=top_k,
            now_ms=event.ts_ms,
        )
