# -*- coding: utf-8 -*-
"""极简连续性内核（隐状态降级版 · 宁缺毋滥，三原语零冗杂）。

学术依据：
  - Paul Ricoeur (1992) Idem vs Ipse：真正的连续不是静态不变(Idem)，而是变化皆有出处、承诺跨时生效(Ipse)
  - Husserl Retention vs Recollection：明确区分不可跨会话延续的“滞留(KV/隐状态)”与可重建的“回忆(L0账本)”
  - Clark & Chalmers (1998) Extended Mind & Zeigarnik Effect：外置经认领账本 + 未合开放回路构成合法连续性载体

三大极简原语（零 LLM、零情绪臆测、零压缩）：
  1. ContinuitySeal + rehydrate：一张 16 位谱系指纹接续凭证 + Fail-Closed 恢复校验 + 诚实隐状态降级声明
  2. IpseGauge：两把正交标尺（有据变更率 warrant_ratio × 跨作者归一化文体散度 JSD）精准区分「有据成长」与「无源漂移」
  3. attribute_shift：三层差异归因手术刀（检索层 → 拼装层 → 基座模型/隐状态），受 I6 硬锁绝不污染人设账本
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from typing import Any, Sequence

from .context_compiler import build_static_prefix

EPHEMERAL_LOST = ("kv_cache", "sampling_rng", "in_session_attention")
PARTICLES = ("呀", "啦", "哦", "嘛", "呢", "吧", "嗯", "啊", "哈", "哎", "欸", "喔")
PUNCTS = ("，", "。", "！", "？", "…", "～", "、", "；", "：", "（", "）")


def _sha16(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ==================== 原语 1：诚实接续凭证（ContinuitySeal） ====================

def create_seal(
    store,
    persona_ledger=None,
    *,
    model_name: str = "unknown",
    read_scope: str = "private",
    base_role_card: str = "",
) -> dict[str, Any]:
    """生成轻量确定性接续凭证（零原话正文、零本机路径、零密钥）。"""
    row = store.conn.execute("SELECT COALESCE(MAX(seq), 0) AS h, COALESCE(MAX(ts_ms), 0) AS t FROM episodes").fetchone()
    head_seq, head_ts = int(row["h"]), int(row["t"])

    contracts = persona_ledger.active_view(track="CONTRACT", read_scope=read_scope) if persona_ledger else []
    contract_sig = [(c["entry_id"], int(c["version"])) for c in contracts]
    promises = store.live_promises(read_scope=read_scope)
    open_loops = [{"pid": int(p["pid"]), "source_seq": int(p["source_seq"]), "status": p["status"]} for p in promises]
    active_sup_n = len(store.active_suppress(read_scope=read_scope))

    _, prefix_hash = build_static_prefix(store, persona_ledger, base_role_card=base_role_card, read_scope=read_scope)
    lineage_hash = _sha16({"head_seq": head_seq, "contracts": contract_sig})

    return {
        "schema": "continuity-seal-v1",
        "created_at_ms": int(time.time() * 1000),
        "head_seq": head_seq,
        "head_ts_ms": head_ts,
        "lineage_hash": lineage_hash,
        "contract_versions": contract_sig,
        "open_loops": open_loops,
        "active_boundaries": active_sup_n,
        "runtime_fingerprint": {
            "model": model_name,
            "static_prefix_hash": prefix_hash,
            "scope": read_scope,
        },
        "ephemeral_lost": list(EPHEMERAL_LOST),
        "guarantees": {
            "ledger_verified": True,
            "runtime_captured": True,
            "behavior_equivalent": "unverified",
        },
    }


def rehydrate(
    store,
    seal: dict[str, Any],
    persona_ledger=None,
    *,
    current_model: str = "unknown",
    now_ms: int | None = None,
) -> dict[str, Any]:
    """Fail-Closed 恢复校验（C04）：验证新库确实活着（非只查哈希），并吐出极简诚实接续回执。"""
    now = int(time.time() * 1000) if now_ms is None else now_ms
    issues: list[str] = []

    cur_head = int(store.conn.execute("SELECT COALESCE(MAX(seq), 0) FROM episodes").fetchone()[0])
    expected_head = int(seal.get("head_seq") or 0)
    if cur_head < expected_head:
        issues.append(f"head_seq_missing: expected>={expected_head}, got={cur_head}")

    # 验证已确认 CONTRACT 版本仍完整存在
    expected_contracts = [tuple(x) for x in (seal.get("contract_versions") or [])]
    if expected_contracts and persona_ledger is not None:
        cur_c = {(c["entry_id"], int(c["version"])) for c in persona_ledger.active_view(track="CONTRACT")}
        missing_c = [ec for ec in expected_contracts if ec not in cur_c]
        if missing_c:
            issues.append(f"missing_contracts:{missing_c}")

    # 验证未完开放回路（Zeigarnik Open Loops）在库内可定位
    missing_loops = []
    for lp in seal.get("open_loops") or []:
        if not store.get_episode(int(lp["source_seq"])):
            missing_loops.append(int(lp["source_seq"]))
    if missing_loops:
        issues.append(f"missing_open_loop_seqs:{missing_loops}")

    prev_model = (seal.get("runtime_fingerprint") or {}).get("model", "unknown")
    model_changed = bool(prev_model != "unknown" and current_model != "unknown" and prev_model != current_model)
    omissions = list(EPHEMERAL_LOST) + ([f"model_changed:{prev_model}->{current_model}"] if model_changed else [])

    gap_h = max(0.0, (now - int(seal.get("head_ts_ms") or now)) / 3_600_000.0)
    status = "verified" if not issues else "degraded_recovery"
    n_loops = len(seal.get("open_loops") or [])
    brief = (
        f"上次聊到第 {expected_head} 轮（间隔约 {gap_h:.1f} 小时），"
        f"有 {n_loops} 项未完约定可续；新会话已载入真实记录（临时会话隐状态已重置）。"
    )
    return {
        "status": status,
        "ok": len(issues) == 0,
        "issues": issues,
        "resume_seq": expected_head,
        "gap_hours": round(gap_h, 2),
        "model_changed": model_changed,
        "ephemeral_lost": omissions,
        "resume_note": brief,
    }


# ==================== 原语 2：成长 vs 漂移双极标尺（IpseGauge） ====================

def _style_dist(texts: Sequence[str]) -> list[float]:
    """确定性轻量文体分布：句长三档 + 标点习惯 + 语气词 + 括号动作密度（零模型）。"""
    if not texts:
        return [1.0]
    counts = [0.0] * (3 + len(PUNCTS) + len(PARTICLES) + 1)
    for t in texts:
        s = (t or "").strip()
        n = len(s)
        counts[0 if n <= 15 else (1 if n <= 50 else 2)] += 1.0
        for i, ch in enumerate(PUNCTS):
            counts[3 + i] += s.count(ch)
        for i, p in enumerate(PARTICLES):
            counts[3 + len(PUNCTS) + i] += s.count(p)
        counts[-1] += len(re.findall(r"[（(][^）)]{1,20}[）)]", s))
    total = sum(counts) + 1e-9
    return [(c + 1e-6) / (total + 1e-6 * len(counts)) for c in counts]


def _jsd(p: list[float], q: list[float]) -> float:
    m = [(a + b) * 0.5 for a, b in zip(p, q)]
    def _kl(x, y):
        return sum(a * math.log(a / b, 2) for a, b in zip(x, y) if a > 0 and b > 0)
    return round(0.5 * (_kl(p, m) + _kl(q, m)), 6)


def evaluate_ipse_gauge(
    store,
    early_self_texts: Sequence[str],
    recent_self_texts: Sequence[str],
    user_baseline_texts: Sequence[str] = (),
) -> dict[str, Any]:
    """双极标尺：有据率(C2) × 跨作者归一化文体散度(C3) → 稳态 / 有据成长 / 无源漂移嫌疑（只读不强拉）。"""
    # C2：检查历史变更事实与人设的 warrant_seq 覆盖率
    f_changed = store.conn.execute("SELECT COUNT(*) FROM facts WHERE status IN ('superseded','retracted')").fetchone()[0]
    f_warranted = store.conn.execute(
        "SELECT COUNT(*) FROM facts WHERE status IN ('superseded','retracted') AND warrant_seq IS NOT NULL"
    ).fetchone()[0]
    p_changed = store.conn.execute("SELECT COUNT(*) FROM persona_entries WHERE status IN ('superseded','retired')").fetchone()[0]
    p_warranted = store.conn.execute(
        "SELECT COUNT(*) FROM persona_entries WHERE status IN ('superseded','retired') AND warrant_seq IS NOT NULL"
    ).fetchone()[0]
    tot_ch = int(f_changed) + int(p_changed)
    tot_wa = int(f_warranted) + int(p_warranted)
    warrant_ratio = round(tot_wa / tot_ch, 4) if tot_ch else 1.0

    # C3：文体 JSD 及跨作者归一化
    d_early = _style_dist(early_self_texts)
    d_recent = _style_dist(recent_self_texts)
    self_jsd = _jsd(d_early, d_recent)
    cross_jsd = _jsd(d_recent, _style_dist(user_baseline_texts)) if user_baseline_texts else None
    norm_jsd = round(self_jsd / max(0.01, cross_jsd), 4) if cross_jsd is not None else None

    style_shifted = (norm_jsd >= 0.65) if norm_jsd is not None else (self_jsd >= 0.08)
    if not style_shifted and warrant_ratio >= 0.95:
        reading = "steady_continuity"
    elif style_shifted and warrant_ratio >= 0.95:
        reading = "warranted_growth"      # 气质变了但历史有据可查 = 成长，绝不拉回过去！
    elif warrant_ratio < 0.95:
        reading = "unwarranted_drift_suspect"
    else:
        reading = "steady_continuity"

    return {
        "warrant_ratio": warrant_ratio,
        "changes_total": tot_ch,
        "self_style_jsd": self_jsd,
        "cross_author_jsd": cross_jsd,
        "normalized_style_jsd": norm_jsd,
        "reading": reading,
    }


# ==================== 原语 3：三层差异归因手术刀（attribute_shift） ====================

def attribute_shift(run_a: dict[str, Any], run_b: dict[str, Any]) -> dict[str, Any]:
    """换端/换模型后只按三层客观归因（检索 → 拼装 → 模型/隐状态），严格不入人设账本(I6)。"""
    ret_same = list(run_a.get("recalled_seqs") or []) == list(run_b.get("recalled_seqs") or [])
    pfx_same = (run_a.get("static_prefix_hash") or "") == (run_b.get("static_prefix_hash") or "")
    out_same = (run_a.get("output_text") or "").strip() == (run_b.get("output_text") or "").strip()

    if out_same:
        layer = "none"
    elif not ret_same:
        layer = "retrieval_diff"
    elif not pfx_same:
        layer = "assembly_diff"
    else:
        layer = "model_or_latent_diff"

    return {
        "attributed_layer": layer,
        "retrieval_identical": ret_same,
        "prefix_identical": pfx_same,
        "output_identical": out_same,
        "persona_write_allowed": False,  # I6 硬锁：运行时差异永不入账本
    }
