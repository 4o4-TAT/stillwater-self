# -*- coding: utf-8 -*-
"""平台无关 MCP (Model Context Protocol) 工具路由器。

可直接挂载到任意 MCP Server（FastMCP / stdio JSON-RPC / DSH / Claude Desktop / Cursor）。
"""
from __future__ import annotations

from typing import Any

from ..engine import StillwaterEngine


class MCPToolRouter:
    """暴露 5 个标准 MCP 工具：memory_ingest / memory_compile / memory_fragment / memory_trace / memory_purge。"""

    def __init__(self, engine: StillwaterEngine):
        self.engine = engine

    @staticmethod
    def tool_schemas() -> list[dict[str, Any]]:
        return [
            {
                "name": "memory_ingest",
                "description": "Write a verbatim turn into Stillwater L0 store with IFC write-gate.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "seq": {"type": "integer"},
                        "text": {"type": "string"},
                        "role": {"type": "string", "default": "user"},
                        "actor": {"type": "string", "default": ""},
                        "conv": {"type": "string", "default": "default"},
                        "scope": {"type": "string", "default": "private"},
                        "ts_ms": {"type": "integer"},
                    },
                    "required": ["seq", "text"],
                },
            },
            {
                "name": "memory_compile",
                "description": "Compile KV-cache friendly 3-segment verbatim messages[] for a user turn.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "user_text": {"type": "string"},
                        "read_scope": {"type": "string", "default": "private"},
                        "persona_id": {"type": "string", "default": "default"},
                        "include_hard_facts": {"type": "boolean", "default": True},
                        "top_k": {"type": "integer", "default": 5},
                    },
                    "required": ["user_text"],
                },
            },
            {
                "name": "memory_fragment",
                "description": "Compile a plain-text dynamic tail memory fragment for direct host prompt slot injection.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "user_text": {"type": "string"},
                        "persona_id": {"type": "string", "default": "default"},
                        "read_scope": {"type": "string", "default": "private"},
                        "top_k": {"type": "integer", "default": 5},
                        "include_hard_facts": {"type": "boolean", "default": False},
                    },
                    "required": ["user_text"],
                },
            },
            {
                "name": "memory_trace",
                "description": "Read-only slow-path inspection around a specific L0 source_seq.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "seq": {"type": "integer"},
                        "radius": {"type": "integer", "default": 2},
                    },
                    "required": ["seq"],
                },
            },
            {
                "name": "memory_purge",
                "description": "C03 4-layer consistent physical deletion with lineage rebuild and verification.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "seq": {"type": "integer"},
                        "reason": {"type": "string", "default": "user_delete_request"},
                    },
                    "required": ["seq"],
                },
            },
        ]

    def dispatch(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "memory_ingest":
            return self.engine.ingest(
                seq=int(arguments["seq"]),
                text=str(arguments["text"]),
                role=str(arguments.get("role", "user")),
                actor=str(arguments.get("actor", "")),
                conv=str(arguments.get("conv", "default")),
                scope=str(arguments.get("scope", "private")),
                ts_ms=arguments.get("ts_ms"),
            )
        if name == "memory_compile":
            return self.engine.compile_turn(
                user_text=str(arguments["user_text"]),
                read_scope=str(arguments.get("read_scope", "private")),
                persona_id=str(arguments.get("persona_id", "default")),
                include_hard_facts=bool(arguments.get("include_hard_facts", True)),
                top_k=int(arguments.get("top_k", 5)),
            )
        if name == "memory_fragment":
            return self.engine.compile_fragment(
                user_text=str(arguments["user_text"]),
                persona_id=str(arguments.get("persona_id", "default")),
                read_scope=str(arguments.get("read_scope", "private")),
                top_k=int(arguments.get("top_k", 5)),
                include_hard_facts=bool(arguments.get("include_hard_facts", False)),
            )
        if name == "memory_trace":
            return self.engine.retriever.memory_trace(
                int(arguments["seq"]),
                radius=int(arguments.get("radius", 2)),
            )
        if name == "memory_purge":
            return self.engine.purge(
                int(arguments["seq"]),
                reason=str(arguments.get("reason", "user_delete_request")),
            )
        raise ValueError(f"Unknown MCP tool: {name}")
