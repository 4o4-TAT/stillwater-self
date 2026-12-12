# -*- coding: utf-8 -*-
"""M6/L3 纯规则断言三对齐（按 GPT 2026-12-10 审阅骨架实现，默认影子模式）。

三函数职责：
  1. extract_numeric_facts：提取带“属性上下文 + 单位 + 数值”的结构化数字项，只比较同一属性（不见数字不同就乱报冲突）
  2. polarity_at：仅检查紧邻对齐谓词作用域内的否定词；作用域不清直接返回 None（弃判）
  3. align_claim_pair：先对齐主体/属性/时间，再输出 support | conflict | uncertain + 证据原文 + source_seq + 触发理由

硬约束：绝不下最终结论、绝不改写模型输出、绝不把结果写回 L0 或人设账本。
"""
from __future__ import annotations

import re
from typing import Any

from .segmentation import extract_terms

NUM_UNIT_RE = re.compile(
    r"(?:([A-Za-z0-9\u4e00-\u9fff]{1,6})\s*)?(\d+(?:\.\d+)?)\s*(GB|MB|TB|G|M|元|块|点|小时|天|周|月|年|岁|度|%|斤|公斤|公里|米|次|条|个|系|Ti|ti|Super)?",
    re.I,
)
NEG_RE = re.compile(r"(不是|不再|没有|没|不|别|并非|从未|绝不|无|never|not|no\b)", re.I)
MODEL_CODE_RE = re.compile(r"\b(?:rtx|gtx|rx|i[3579]|m[1-5]|qwen|gpt|deepseek)[\s\-]?\d{2,4}[a-z]*\b", re.I)


def extract_numeric_items(text: str) -> list[dict[str, str]]:
    """带属性前缀与单位的数字/型号抽取，避免拿'12点睡'和'12块外卖'胡乱比对。"""
    items: list[dict[str, str]] = []
    # 先抽型号类专名（如 RTX 5070 / 4060）
    for m in MODEL_CODE_RE.finditer(text or ""):
        raw = m.group(0).strip().lower()
        prefix = re.sub(r"\d+.*", "", raw).strip(" -")
        num = re.search(r"\d+", raw).group(0)
        items.append({"kind": "model", "attr": prefix or "model", "value": num, "unit": "", "raw": m.group(0).strip()})

    for m in NUM_UNIT_RE.finditer(text or ""):
        prefix = (m.group(1) or "").strip().lower()
        num = m.group(2)
        unit = (m.group(3) or "").strip().lower()
        if not unit and not prefix and len(num) < 3:
            continue
        # 若已被 model 捕获跳过重复
        if any(it["value"] == num and it["kind"] == "model" for it in items):
            continue
        items.append({"kind": "measure", "attr": prefix, "value": num, "unit": unit, "raw": m.group(0).strip()})
    return items


def polarity_at(text: str, anchor_term: str) -> int | None:
    """只检查紧邻对齐谓词左侧 6 字内的否定词；作用域不清（出现转折/条件/多重否定）返回 None 弃判。"""
    if not text or not anchor_term:
        return None
    idx = text.lower().find(anchor_term.lower())
    if idx < 0:
        return None
    window_left = text[max(0, idx - 6):idx]
    # 含条件/假设/转折语境：作用域不清，宁可弃判
    if any(w in text[max(0, idx - 12):idx + len(anchor_term) + 6] for w in ("如果", "假如", "除非", "哪怕", "虽然", "但是")):
        return None
    negs = list(NEG_RE.finditer(window_left))
    if len(negs) >= 2:
        return None
    return -1 if len(negs) == 1 else 1


def align_claim_pair(user_claim: str, evidence_text: str, *, source_seq: int | None = None) -> dict[str, Any]:
    """比对「用户当前断言」×「已召回单条原话」，输出 support / conflict / uncertain。"""
    u_terms = extract_terms(user_claim)
    e_terms = extract_terms(evidence_text)
    shared = sorted(u_terms & e_terms)

    # 先查对齐的型号/数值冲突（仅在同属性/同单位或有共同主题词时比对）
    u_nums = extract_numeric_items(user_claim)
    e_nums = extract_numeric_items(evidence_text)
    for un in u_nums:
        for en in e_nums:
            same_unit = bool(un["unit"] and un["unit"] == en["unit"])
            same_model_family = (un["kind"] == "model" and en["kind"] == "model" and un["attr"] == en["attr"])
            same_attr_with_topic = bool(shared and (un["attr"] and un["attr"] == en["attr"]))
            # 若用户只说裸数字如“明明是 4060”，而证据里含型号“RTX 5070”且共享“显卡”等实体词
            bare_vs_model = bool(shared and (un["kind"] == "model" or en["kind"] == "model") and len(un["value"]) == len(en["value"]) == 4)
            if same_unit or same_model_family or same_attr_with_topic or bare_vs_model:
                if un["value"] != en["value"]:
                    return {
                        "decision": "conflict",
                        "reason": f"同属性数值/型号不一致（当前断言 {un['raw']} vs 历史原话 {en['raw']}）",
                        "source_seq": source_seq,
                        "evidence": evidence_text,
                        "shared_terms": shared[:6],
                    }
                return {
                    "decision": "support",
                    "reason": f"同属性数值/型号一致（{en['raw']}）",
                    "source_seq": source_seq,
                    "evidence": evidence_text,
                    "shared_terms": shared[:6],
                }

    # 无明显主体/属性重叠时，直接 uncertain（标题像或字面差异大都不算冲突）
    if not shared:
        return {
            "decision": "uncertain",
            "reason": "未对齐同一主体或属性，弃判",
            "source_seq": source_seq,
            "evidence": evidence_text,
            "shared_terms": [],
        }

    # 极性比对（选最长的共享核心词作为谓词锚点）
    anchor = max(shared, key=len)
    p_u = polarity_at(user_claim, anchor)
    p_e = polarity_at(evidence_text, anchor)
    if p_u is not None and p_e is not None:
        if p_u != p_e:
            return {
                "decision": "conflict",
                "reason": f"对齐锚点「{anchor}」极性相反（当前断言 vs 历史原话）",
                "source_seq": source_seq,
                "evidence": evidence_text,
                "shared_terms": shared[:6],
            }
        return {
            "decision": "support",
            "reason": f"对齐锚点「{anchor}」极性一致",
            "source_seq": source_seq,
            "evidence": evidence_text,
            "shared_terms": shared[:6],
        }

    return {
        "decision": "uncertain",
        "reason": "否定作用域不清或信息不足，弃判",
        "source_seq": source_seq,
        "evidence": evidence_text,
        "shared_terms": shared[:6],
    }


def scan_evidence_claims(user_claim: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """对候选证据列表批量跑 L3 断言对齐（影子审计用）。"""
    out = []
    for c in candidates:
        res = align_claim_pair(user_claim, c.get("text", ""), source_seq=c.get("seq"))
        if res["decision"] != "uncertain":
            out.append(res)
    return out
