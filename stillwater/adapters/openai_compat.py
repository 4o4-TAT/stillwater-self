# -*- coding: utf-8 -*-
"""OpenAI / DeepSeek / Ollama 兼容对话包装器。"""
from __future__ import annotations

import time
from typing import Any, Callable

from ..engine import StillwaterEngine


class OpenAIAdapter:
    """将标准 OpenAI-style messages[] 与 chat completion 调用透明接入 StillwaterEngine。"""

    def __init__(self, engine: StillwaterEngine, *, conv_id: str = "default", scope: str = "private"):
        self.engine = engine
        self.conv_id = conv_id
        self.scope = scope

    def _next_seq(self) -> int:
        row = self.engine.store.conn.execute("SELECT COALESCE(MAX(seq), 0) FROM episodes").fetchone()
        return int(row[0]) + 1

    def prepare_messages(
        self,
        user_text: str,
        *,
        near_turns: list[dict[str, str]] | None = None,
        top_k: int = 5,
        auto_ingest_user: bool = True,
        now_ms: int | None = None,
    ) -> dict[str, Any]:
        ts = int(time.time() * 1000) if now_ms is None else now_ms
        pack = self.engine.compile_turn(
            user_text=user_text,
            near_turns=near_turns,
            read_scope=self.scope,
            top_k=top_k,
            now_ms=ts,
        )
        if auto_ingest_user:
            self.engine.ingest(
                seq=self._next_seq(),
                text=user_text,
                role="user",
                actor="user",
                conv=self.conv_id,
                scope=self.scope,
                ts_ms=ts,
            )
        return pack

    def record_assistant_reply(self, assistant_text: str, *, now_ms: int | None = None) -> dict[str, Any]:
        ts = int(time.time() * 1000) if now_ms is None else now_ms
        return self.engine.ingest(
            seq=self._next_seq(),
            text=assistant_text,
            role="assistant",
            actor="assistant",
            conv=self.conv_id,
            scope=self.scope,
            ts_ms=ts,
        )

    def chat(
        self,
        user_text: str,
        llm_call: Callable[[list[dict[str, str]]], str],
        *,
        near_turns: list[dict[str, str]] | None = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """一站式对话封装：编译上下文 -> 调用任意模型函数 -> 写入双方原话。"""
        pack = self.prepare_messages(user_text, near_turns=near_turns, top_k=top_k, auto_ingest_user=True)
        reply = llm_call(pack["messages"])
        self.record_assistant_reply(reply)
        return {"reply": reply, "cache_metrics": pack.get("cache_metrics", {}), "metamemory": pack.get("metamemory", {})}
