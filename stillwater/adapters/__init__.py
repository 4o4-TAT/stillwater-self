# -*- coding: utf-8 -*-
"""Stillwater 通用平台适配层（脱离任何特定聊天软件或宿主绑定）。

提供三种开箱即用的标准接入方式：
  - OpenAIAdapter: 适配任意 OpenAI / DeepSeek / Claude / Ollama 兼容对话客户端
  - ChannelAdapter + TurnEvent: 适配任意 IM / Bot（QQ / Discord / Telegram / 飞书 / 微信等）
  - MCPToolRouter: 暴露标准 MCP 工具协议（memory_ingest / memory_compile / memory_trace / memory_purge）
"""
from .channel import ChannelAdapter, TurnEvent
from .mcp_tools import MCPToolRouter
from .openai_compat import OpenAIAdapter
from .sync_bridge import ExternalSyncBridge

__all__ = ["ChannelAdapter", "TurnEvent", "OpenAIAdapter", "MCPToolRouter", "ExternalSyncBridge"]
