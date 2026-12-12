# -*- coding: utf-8 -*-
"""M4 双强度动力学 (S, R) 与四态保留引擎。

学术依据：
  - Bjork & Bjork (1992) New Theory of Disuse：存储强度 S 与提取强度 R 物理分离
  - Anderson & Schooler (1991) ACT-R：统一 d=0.5 幂律激活 B = ln(Σ t_k^-0.5)，删去人为重要度分级
  - FSRS 可提取性公式：R(t, S) = (1 + t / (9*S))^-1
  - Tulving & Pearlstone (1966)：遗忘 = 可及性降入 dormant 沉睡池 ≠ 物理删除，强线索/时间窗可逆唤醒
  - 防自噬非对称衰减：L2_self_utterance 的 S 上限受限（30 天），不压制 L1_self_confirmed
"""
from __future__ import annotations

import json
import math
import time
from typing import Any

D_UNIFORM = 0.5
MIN_ELAPSED_DAYS = 1.0 / 24.0
S_CAP_BY_TIER = {
    "L0_user_direct": 730.0,
    "L1_self_confirmed": 730.0,
    "L2_self_utterance": 30.0,
    "L3_third_party_hearsay": 14.0,
    "L4_derived_index": 7.0,
}
SELF_ACCESS_PENALTY = 0.35      # L2 普通自产的温和可及性降权，防复读霸占热池
DORMANT_R_THRESHOLD = 0.35
DORMANT_AFTER_DAYS = 30.0
DAILY_DORMANT_CAP = 200


def actr_base_activation(access_log_ms: list[int], now_ms: int, d: float = D_UNIFORM) -> float:
    if not access_log_ms:
        return -10.0
    total = 0.0
    for ts in access_log_ms:
        days = max(MIN_ELAPSED_DAYS, (now_ms - float(ts)) / 86_400_000.0)
        total += days ** (-d)
    return math.log(total) if total > 0 else -10.0


def fsrs_retrievability(days_since_last: float, stability_s: float, interference_pen: float = 0.0) -> float:
    s = max(0.5, float(stability_s or 7.0))
    t = max(0.0, float(days_since_last))
    r = (1.0 + t / (9.0 * s)) ** (-1.0)
    pen = min(0.5, max(0.0, float(interference_pen or 0.0)))
    return max(0.0, min(1.0, r * (1.0 - pen)))


def desirable_difficulty_gain(s_old: float, r_before: float, trust_tier: str) -> float:
    """必要难度加固（Bjork 1992 / FSRS）：快忘时被成功唤起增幅大，刚提过几乎不涨。"""
    cap = S_CAP_BY_TIER.get(trust_tier, 30.0)
    gain_mult = 1.0 + 0.55 * max(0.0, 1.0 - r_before) + 0.05
    return min(cap, max(0.5, float(s_old)) * gain_mult)


class RetentionEngine:
    def __init__(self, store):
        self.store = store

    def effective_strength(self, ep: dict[str, Any], now_ms: int | None = None) -> dict[str, float]:
        now = int(time.time() * 1000) if now_ms is None else now_ms
        try:
            log = json.loads(ep.get("access_log_json") or "[]")
        except Exception:
            log = []
        last_ms = int(ep.get("last_access_ms") or ep.get("ts_ms") or now)
        days_last = max(0.0, (now - last_ms) / 86_400_000.0)
        s = float(ep.get("stability_s") or 7.0)
        pen = float(ep.get("interference_pen") or 0.0)
        r = fsrs_retrievability(days_last, s, pen)
        b = actr_base_activation(log, now)
        tier = ep.get("trust_tier") or "L0_user_direct"
        b_eff = b - (SELF_ACCESS_PENALTY if tier == "L2_self_utterance" else 0.0)
        return {"S": round(s, 3), "R": round(r, 4), "B": round(b, 4), "B_eff": round(b_eff, 4), "days_idle": round(days_last, 2)}

    def record_recall(self, seq: int, now_ms: int | None = None) -> dict[str, Any]:
        """仅在真正被召回并注入上下文时调用：追加 access_log、按必要难度加固 S、若在 dormant 则可逆唤醒。"""
        ep = self.store.get_episode(seq)
        if not ep or ep["state"] == "quarantined":
            return {"updated": False}
        now = int(time.time() * 1000) if now_ms is None else now_ms
        try:
            log = json.loads(ep.get("access_log_json") or "[]")
        except Exception:
            log = []
        # 同一分钟内防重复计次（避免单轮自强化）
        if log and abs(now - int(log[-1])) < 60_000:
            return {"updated": False, "reason": "same_minute_dedup"}

        st = self.effective_strength(ep, now)
        s_new = desirable_difficulty_gain(st["S"], st["R"], ep["trust_tier"])
        log.append(now)
        was_dormant = ep["state"] == "dormant"
        new_state = "hot" if was_dormant else ep["state"]
        self.store.conn.execute(
            "UPDATE episodes SET state=?, stability_s=?, last_access_ms=?, access_log_json=? WHERE seq=?",
            (new_state, s_new, now, json.dumps(log), seq),
        )
        self.store.conn.commit()
        return {"updated": True, "seq": seq, "S_old": st["S"], "S_new": round(s_new, 3), "R_before": st["R"], "reinstated": was_dormant}

    def sweep_to_dormant(
        self,
        *,
        now_ms: int | None = None,
        r_threshold: float = DORMANT_R_THRESHOLD,
        after_days: float = DORMANT_AFTER_DAYS,
        daily_cap: int = DAILY_DORMANT_CAP,
    ) -> dict[str, Any]:
        """离线巩固调用：把长期未访问且可提取性低于阈值的热记忆迁入沉睡池（不删原话）。"""
        now = int(time.time() * 1000) if now_ms is None else now_ms
        rows = self.store.conn.execute("SELECT * FROM episodes WHERE state='hot' ORDER BY last_access_ms ASC").fetchall()
        moved = []
        for r in rows:
            if len(moved) >= daily_cap:
                break
            ep = dict(r)
            # d=0 状态机保护：绑定活跃硬事实 / 未完结承诺(pending|due) / 生效中边界规则的原话绝不沉睡；
            # 承诺完结(kept/dropped)或边界解除(lifted)后自动交回 d=0.5 正常演化。
            protected = (
                self.store.conn.execute(
                    "SELECT 1 FROM facts WHERE source_seq=? AND status='active' AND hard=1 LIMIT 1", (ep["seq"],)
                ).fetchone()
                or self.store.conn.execute(
                    "SELECT 1 FROM promises WHERE source_seq=? AND status IN ('pending','due') LIMIT 1", (ep["seq"],)
                ).fetchone()
                or self.store.conn.execute(
                    "SELECT 1 FROM suppress_rules WHERE source_seq=? AND status='active' LIMIT 1", (ep["seq"],)
                ).fetchone()
            )
            if protected:
                continue
            st = self.effective_strength(ep, now)
            if st["days_idle"] >= after_days and st["R"] < r_threshold:
                self.store.conn.execute("UPDATE episodes SET state='dormant' WHERE seq=?", (ep["seq"],))
                moved.append(ep["seq"])
        if moved:
            self.store.log_audit("sleep_dormant", f"count={len(moved)}", "M4-DORMANT", "low_retrievability", {"seqs": moved[:30]})
        self.store.conn.commit()
        return {"moved_to_dormant": len(moved), "seqs": moved}

    def apply_mild_interference(self, *, sim_threshold: float = 0.72, delta: float = 0.08) -> dict[str, int]:
        """温和同类干扰（Anderson et al. 1994）：高度重复的较旧日常片段小幅加干扰惩罚，绝不删原话、不压冲突事实。"""
        rows = self.store.conn.execute(
            "SELECT seq, conv, text, interference_pen FROM episodes WHERE state='hot' ORDER BY ts_ms DESC"
        ).fetchall()
        seen_by_conv: dict[str, list[set[str]]] = {}
        demoted = 0
        for r in rows:
            txt = r["text"] or ""
            bgs = {txt[i:i + 2] for i in range(len(txt) - 1)} if len(txt) > 1 else set()
            if len(bgs) < 4:
                continue
            prev_list = seen_by_conv.setdefault(r["conv"], [])
            hit = False
            for pb in prev_list[:30]:
                inter = len(bgs & pb)
                union = len(bgs | pb)
                if union and (inter / union) >= sim_threshold:
                    hit = True
                    break
            if hit:
                new_pen = min(0.45, float(r["interference_pen"] or 0.0) + delta)
                self.store.conn.execute("UPDATE episodes SET interference_pen=? WHERE seq=?", (new_pen, r["seq"]))
                demoted += 1
            else:
                prev_list.append(bgs)
        self.store.conn.commit()
        return {"demoted": demoted}

    def calibrate_noise_tau(self, retriever, probes: list[str] | None = None, percentile: float = 0.99) -> float:
        """统计学标定空召回底噪阈值 τ（v0.4 F1）：取无关随机查询得分的 99 分位，拒绝拍脑袋。"""
        probes = probes or [
            "量子力学超导相位跃迁常数",
            "南极洲企鹅迁徙经纬度坐标",
            "中世纪拜占庭帝国税制改革",
            "热带雨林树冠层光合作用速率",
            "木星大红斑大气风暴气压模型",
            "古罗马水道桥石灰砂浆配比",
            "深海热液喷口硫化物矿物结晶",
            "冰岛地热发电厂涡轮机维护周期",
        ]
        scores = []
        for q in probes:
            res = retriever.search_fast(q, top_k=3, record_access=False, apply_tau=False)
            if res["candidates"]:
                scores.append(res["candidates"][0]["score"])
            else:
                scores.append(0.0)
        scores.sort()
        if not scores:
            return 0.0
        idx = min(len(scores) - 1, int(math.floor(percentile * (len(scores) - 1))))
        return round(scores[idx], 6)
