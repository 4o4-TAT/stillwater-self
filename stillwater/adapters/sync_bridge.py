# -*- coding: utf-8 -*-
"""外部双库并存与幂等镜像桥（ExternalSyncBridge）。

适用于宿主自身已维护一套主对话库（如 DSH / QQ / SillyTavern / 业务 DB），
同时希望把对话安全、幂等地镜像进 Stillwater 记忆内核的场景：
  1. mirror_turn：基于 external_id 做幂等映射（持久化在 SQLite meta 表 + 内存缓存），同一 external_id 重复投递不重复写入；
  2. purge_by_external_id：默认只清理 Stillwater 自己库中对应 seq（绝不碰外部库）；仅当显式注册 on_purge 回调时才通知宿主。
"""
from __future__ import annotations

import json
from typing import Any, Callable

from ..engine import StillwaterEngine

_META_KEY = "external_sync_map_v1"


class ExternalSyncBridge:
    """双库并存幂等镜像桥：仅导入 StillwaterEngine，严守 adapters DAG 边界。"""

    def __init__(
        self,
        engine: StillwaterEngine,
        on_purge: Callable[[str, int, str], Any] | None = None,
    ):
        self.engine = engine
        self.on_purge = on_purge
        self._ext_to_seq: dict[str, int] = self._load_map()

    def _load_map(self) -> dict[str, int]:
        row = self.engine.store.conn.execute(
            "SELECT value FROM meta WHERE key=?", (_META_KEY,)
        ).fetchone()
        if not row:
            return {}
        try:
            raw = json.loads(row["value"])
            if isinstance(raw, dict):
                return {str(k): int(v) for k, v in raw.items()}
        except Exception:
            pass
        return {}

    def _save_map(self) -> None:
        self.engine.store.conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
            (_META_KEY, json.dumps(self._ext_to_seq, ensure_ascii=False)),
        )
        self.engine.store.conn.commit()

    def _next_seq(self) -> int:
        row = self.engine.store.conn.execute("SELECT COALESCE(MAX(seq), 0) FROM episodes").fetchone()
        max_ep = int(row[0]) if row else 0
        max_mapped = max(self._ext_to_seq.values(), default=0)
        return max(max_ep, max_mapped) + 1

    def lookup_seq(self, external_id: str) -> int | None:
        key = str(external_id)
        return self._ext_to_seq.get(key)

    def mirror_turn(
        self,
        external_id: str,
        text: str,
        role: str = "user",
        actor: str = "",
        conv_id: str = "default",
        scope: str = "private",
        ts_ms: int | None = None,
    ) -> dict[str, Any]:
        """按 external_id 幂等镜像一条对话到 Stillwater L0 库。"""
        ext_key = str(external_id).strip()
        if not ext_key:
            return {"committed": False, "deduped": False, "seq": 0, "reason": "external_id 不能为空"}

        if ext_key in self._ext_to_seq:
            return {
                "committed": False,
                "deduped": True,
                "seq": self._ext_to_seq[ext_key],
            }

        seq = self._next_seq()
        res = self.engine.ingest(
            seq=seq,
            text=text,
            role=role,
            actor=actor or None,
            conv=conv_id,
            scope=scope,
            ts_ms=ts_ms,
        )
        committed = bool(res.get("committed"))
        if committed:
            self._ext_to_seq[ext_key] = seq
            self._save_map()
        out = {
            "committed": committed,
            "deduped": False,
            "seq": seq if committed else 0,
        }
        if not committed and "crisis" in res:
            out["crisis"] = res["crisis"]
        if not committed and "rule" in res:
            out["rule"] = res["rule"]
            out["reason"] = res.get("reason", "")
        return out

    def purge_by_external_id(
        self,
        external_id: str,
        reason: str = "user_delete_request",
    ) -> dict[str, Any]:
        """按 external_id 仅清理 Stillwater 自身库中的对应 seq；仅在显式提供 on_purge 时通知宿主。"""
        ext_key = str(external_id).strip()
        seq = self._ext_to_seq.get(ext_key)
        if seq is None:
            return {"purged": False, "external_id": ext_key, "seq": None, "host_notified": False, "reason": "external_id 未镜像"}

        purge_res = self.engine.purge(seq, reason=reason)
        if purge_res.get("purged"):
            self._ext_to_seq.pop(ext_key, None)
            self._save_map()

        host_notified = False
        if purge_res.get("purged") and self.on_purge is not None:
            self.on_purge(ext_key, seq, reason)
            host_notified = True

        return {
            **purge_res,
            "external_id": ext_key,
            "host_notified": host_notified,
        }
