# -*- coding: utf-8 -*-
"""M5 影子语境锚 + 可插拔本地向量后端（Fuzzy-Trace Gist 导航 + Contextual Retrieval + FAISS）。

铁律：
  - 影子锚（L1）允许补客观概念槽、同回合问答语境、同事件主题与时间归一化，**永不直接注入上下文**
  - 检索只返回 source_seq，由调用方回 L0 取不可变原话（clipped == 0）
  - 向量后端可插拔：支持 Qwen3-Embedding-0.6B ONNX / bge-small-zh-v1.5 ONNX / 无模型自动退化，
    FAISS IndexIDMap2 支撑按 source_seq 精准删除（C03）。
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import time
from typing import Any

from .segmentation import extract_terms
from .utterance_signals import CONCEPT_SLOT_RULES, extract_concept_tags, expand_query_concepts

PRONOUNS = ("那件事", "那个", "这个", "它", "他", "她", "上次", "老规矩", "之前那个", "那家店", "那批", "那天", "那边", "那铺子", "那套")
DEFAULT_MODEL_CANDIDATES = (
    os.environ.get("STILLWATER_EMBED_MODEL_DIR", ""),
    "./models/Qwen3-Embedding-0.6B-onnx",
    "./models/bge-small-zh-v1.5",
)
QWEN_INSTRUCT_PREFIX = "Instruct: 检索包含用户事实声明、约定或过往经历的中文对话记录\nQuery: "


def _norm_date(ts_ms: int) -> str:
    try:
        dt = _dt.datetime.fromtimestamp(ts_ms / 1000.0)
        return dt.strftime("%Y-%m-%d %Y年%m月")
    except Exception:
        return ""


def build_rule_shadow_anchor(
    ep: dict[str, Any],
    prev_entities: list[str],
    event_topics: str = "",
    *,
    partner_text: str = "",
) -> tuple[str, list[str], str]:
    """纯规则生成去指代 + 概念槽 + 同回合语境影子锚（零模型、零情绪词、永不注入）。"""
    text = ep.get("text") or ""
    ents = sorted(extract_terms(text))[:14]
    partner_ents = sorted(extract_terms(partner_text))[:10] if partner_text else []
    time_norm = _norm_date(int(ep.get("ts_ms") or 0))

    # 1. 短句或含指代词时继承上一轮核心实体（解决 T41“腰不好”未提主语“我爸”的问题）
    carried: list[str] = []
    if prev_entities and (any(p in text for p in PRONOUNS) or len(text) <= 28):
        carried = [e for e in prev_entities if e not in ents][:6]

    # 2. 客观概念槽（覆盖原话 + 同回合搭档句）
    concept_tags = extract_concept_tags(text + " " + (partner_text or ""))

    parts = [text]
    if partner_text:
        # 仅取同回合搭档句的核心词作语境消歧，不把搭档句冒充本句原话
        p_short = partner_text.strip()[:90]
        parts.append("回合语境:" + p_short)
    if carried:
        parts.append("上文实体:" + " ".join(carried))
    if event_topics:
        parts.append("事件主题:" + event_topics)
    if concept_tags:
        parts.append("概念槽:" + " ".join(concept_tags))
    if time_norm:
        parts.append("时间:" + time_norm)

    anchor = " | ".join(parts)
    merged_ents = sorted(set(ents) | set(carried) | set(partner_ents[:6]))[:18]
    return anchor, merged_ents, time_norm


class VectorBackend:
    """可插拔本地向量索引：优先 FAISS IndexIDMap2，自动探测 Qwen3/bge ONNX，缺模型时优雅降级。"""

    def __init__(self, model_dir: str | None = None, *, enable_model: bool = True):
        self.model_dir = self._resolve_model_dir(model_dir) if enable_model else ""
        self.is_qwen = "qwen" in self.model_dir.lower()
        self._tok = None
        self._sess = None
        self._dim = 0
        self._faiss = None
        self._index = None
        self._np = None
        self._mem_vecs: dict[int, Any] = {}
        self.ready = False
        if self.model_dir:
            self._init_runtime()

    @staticmethod
    def _resolve_model_dir(explicit: str | None) -> str:
        cands = [explicit] if explicit else list(DEFAULT_MODEL_CANDIDATES)
        for c in cands:
            if c and os.path.isdir(c) and os.path.isfile(os.path.join(c, "model.onnx")):
                return c
        return ""

    def _init_runtime(self) -> None:
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
            self._np = np
            self._tok = Tokenizer.from_file(os.path.join(self.model_dir, "tokenizer.json"))
            self._tok.enable_truncation(max_length=2048 if self.is_qwen else 512)
            self._sess = ort.InferenceSession(
                os.path.join(self.model_dir, "model.onnx"),
                providers=["CPUExecutionProvider"],
            )
            try:
                import faiss
                self._faiss = faiss
            except Exception:
                self._faiss = None
            self.ready = True
        except Exception:
            self.ready = False

    def encode(self, texts: list[str], *, is_query: bool = False, batch_size: int = 32):
        if not self.ready or not texts:
            return None
        np = self._np
        proc = [
            (QWEN_INSTRUCT_PREFIX + str(t or "")) if (is_query and self.is_qwen) else str(t or "")
            for t in texts
        ]
        names = {i.name for i in self._sess.get_inputs()}
        chunks = []
        for s in range(0, len(proc), batch_size):
            batch = proc[s:s + batch_size]
            encs = [self._tok.encode(t) for t in batch]
            maxlen = max(1, max(len(e.ids) for e in encs))
            ids = np.zeros((len(batch), maxlen), dtype=np.int64)
            mask = np.zeros((len(batch), maxlen), dtype=np.int64)
            for i, e in enumerate(encs):
                ids[i, :len(e.ids)] = e.ids
                mask[i, :len(e.ids)] = 1
            feeds = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in names:
                feeds["token_type_ids"] = np.zeros_like(ids)
            out = self._sess.run(None, feeds)[0]
            m = mask[:, :, None].astype(np.float32)
            vec = (out * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-9, None)
            vec = vec / np.clip(np.linalg.norm(vec, axis=1, keepdims=True), 1e-9, None)
            chunks.append(vec.astype(np.float32))
        return np.vstack(chunks) if chunks else None

    def _ensure_index(self, dim: int) -> None:
        if self._dim == dim and self._index is not None:
            return
        self._dim = dim
        if self._faiss is not None:
            base = self._faiss.IndexFlatIP(dim)
            self._index = self._faiss.IndexIDMap2(base)
        else:
            self._index = None

    def upsert_batch(self, seqs: list[int], texts: list[str]) -> int:
        if not self.ready or not seqs:
            return 0
        vecs = self.encode(texts, is_query=False)
        if vecs is None:
            return 0
        self._ensure_index(int(vecs.shape[1]))
        for sq in seqs:
            if int(sq) in self._mem_vecs:
                self.remove(int(sq))
        for sq, vrow in zip(seqs, vecs):
            self._mem_vecs[int(sq)] = vrow
        if self._index is not None:
            ids = self._np.array([int(sq) for sq in seqs], dtype=self._np.int64)
            self._index.add_with_ids(vecs, ids)
        return len(seqs)

    def upsert(self, seq: int, text: str) -> bool:
        return self.upsert_batch([int(seq)], [text]) > 0

    def remove_status(self, seq: int) -> dict[str, Any]:
        """带状态返回的安全向量移除：区分 removed / not_found / failed，失败不提前删内存追踪，支持幂等重试。"""
        sq = int(seq)
        in_mem = sq in self._mem_vecs
        if not in_mem and self._index is None:
            return {"status": "not_found", "removed": 0, "error": ""}
        if self._index is not None and in_mem:
            try:
                ids = self._np.array([sq], dtype=self._np.int64)
                self._index.remove_ids(ids)
            except Exception as exc:
                return {"status": "failed", "removed": 0, "error": str(exc)}
        if in_mem:
            self._mem_vecs.pop(sq, None)
            return {"status": "removed", "removed": 1, "error": ""}
        return {"status": "not_found", "removed": 0, "error": ""}

    def remove(self, seq: int) -> int:
        res = self.remove_status(seq)
        if res["status"] == "failed":
            raise RuntimeError(res["error"] or f"vector remove failed for seq={seq}")
        return int(res["removed"])

    def search(self, query: str, top_k: int = 30) -> list[tuple[int, float]]:
        if not self.ready or not self._mem_vecs:
            return []
        qvec = self.encode([query], is_query=True)
        if qvec is None:
            return []
        k = min(top_k, len(self._mem_vecs))
        if self._index is not None:
            scores, ids = self._index.search(qvec, k)
            out = []
            for sc, sid in zip(scores[0], ids[0]):
                if int(sid) >= 0:
                    out.append((int(sid), float(sc)))
            return out
        q = qvec[0]
        scored = [(sid, float(self._np.dot(q, v))) for sid, v in self._mem_vecs.items()]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:k]


class ShadowIndexer:
    """负责为全部 L0 原话旁路生成 L1 影子锚，并同步更新 FTS5 与 FAISS 向量索引。"""

    def __init__(self, store, vector_backend: VectorBackend | None = None):
        self.store = store
        self.vec = vector_backend or VectorBackend(enable_model=False)
        self.store.register_vector_purge_hook(self.vec.remove)

    def rebuild_all(self, *, manage_tx: bool = True, update_vectors: bool = True) -> dict[str, int]:
        rows = self.store.conn.execute(
            """SELECT e.seq, e.ts_ms, e.conv, e.role, e.text, e.event_id,
                      COALESCE(ev.topic_keys, '') AS topic_keys
               FROM episodes e
               LEFT JOIN events ev ON e.event_id = ev.event_id
               ORDER BY e.seq ASC"""
        ).fetchall()
        eps = [dict(r) for r in rows]
        now = int(time.time() * 1000)
        prev_by_conv: dict[str, list[str]] = {}
        batch_seqs: list[int] = []
        batch_texts: list[str] = []

        def _apply():
            self.store.conn.execute("DELETE FROM shadow_anchors")
            self.store.conn.execute("DELETE FROM fts_episodes")
            for idx, ep in enumerate(eps):
                prev_ents = prev_by_conv.get(ep["conv"], [])
                # 同会话紧邻的搭档回复（user <-> assistant 互作语境消歧）
                partner = ""
                if idx + 1 < len(eps) and eps[idx + 1]["conv"] == ep["conv"] and eps[idx + 1]["role"] != ep["role"]:
                    if abs(eps[idx + 1]["ts_ms"] - ep["ts_ms"]) <= 120_000:
                        partner = eps[idx + 1]["text"]
                elif idx - 1 >= 0 and eps[idx - 1]["conv"] == ep["conv"] and eps[idx - 1]["role"] != ep["role"]:
                    if abs(ep["ts_ms"] - eps[idx - 1]["ts_ms"]) <= 120_000:
                        partner = eps[idx - 1]["text"]

                anchor, ents, tnorm = build_rule_shadow_anchor(
                    ep, prev_ents, ep.get("topic_keys", ""), partner_text=partner
                )
                prev_by_conv[ep["conv"]] = ents
                self.store.conn.execute(
                    """INSERT OR REPLACE INTO shadow_anchors(source_seq, anchor_text, entities_json, time_norm, updated_at)
                       VALUES(?,?,?,?,?)""",
                    (ep["seq"], anchor, json.dumps(ents, ensure_ascii=False), tnorm, now),
                )
                self.store.upsert_fts(ep["seq"], anchor)
                batch_seqs.append(int(ep["seq"]))
                batch_texts.append(anchor)

        if manage_tx:
            with self.store.conn:
                _apply()
        else:
            _apply()

        vec_count = self.vec.upsert_batch(batch_seqs, batch_texts) if (update_vectors and self.vec.ready and batch_seqs) else 0
        return {"anchors": len(batch_seqs), "vectors": vec_count}
