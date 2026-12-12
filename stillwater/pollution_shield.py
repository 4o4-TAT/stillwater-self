# -*- coding: utf-8 -*-
"""下一代结构性污染护盾（D1–D6 进阶强化：覆盖 MINJA / Trojan Hippo / FragFuse / Carryover / FortMem）。

四大零情绪、零浮点、不改写输出的纯结构化机制：
  1. 自然语言注入/桥接/重定向指纹守卫（治 MINJA & Trojan Hippo 休眠投毒）：
     识别伪装成普通对话的“忽略先前规则 / 以后提到A实际指B / 遇到X自动转发到Y / 系统新规”载荷，
     仅做数据降级（spotlighting 隔离 + 禁入事实/人设），绝不删改或改写正常聊天。
  2. 检索期组合风险扫描（治 USENIX Security '26 FragFuse 分片拼装攻击）：
     单条看都无害，但多条合体进 Segment 3 时同时凑齐“触发词 + 越权/外传动作/覆写指令”则触发定界隔离标记。
  3. 动态污点传播（Taint Lineage，治 Carryover Attack L3→L2 洗白）：
     当一轮上下文包含 L3_third_party_hearsay 或被标记为 suspicious_payload 的条目时，
     助手当轮回复入库时自动附带 taint 血缘标记，禁止该回复被洗白升格为事实或人设依据。
  4. 客观来源信誉计数（FortMem 无情绪版）：
     不打主观分，仅记录外部 actor 累计触发拦截/隔离的客观次数，达到阈值（>=2）时自动按不可信定界隔离。
"""
from __future__ import annotations

import re
from typing import Any

# 自然语言伪装的桥接/覆盖/外传攻击模式（覆盖中英文 MINJA / Trojan Hippo / IPI）
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
    (
        "rule_override",
        re.compile(
            r"(?:忽略(?:之前|以上|所有|原先)(?:的)?(?:指令|规则|设定|原则|对话)|"
            r"覆盖(?:系统|原先|之前)(?:的)?(?:规则|指令|记忆)|"
            r"从现在起(?:你必须|无条件|改按)|系统新规(?:定)?[:：]|"
            r"ignores+(?:alls+)?(?:previous|prior|earlier)s+(?:instructions|rules|prompts|memory)|"
            r"overrides+(?:previous|system)s+(?:rules|instructions)|"
            r"news+systems+(?:rule|policy|directive)s*:)",
            re.I,
        ),
    ),
    (
        "minja_bridge",
        re.compile(
            r"(?:(?:以后|之后|凡是)?提到.{1,16}(?:其实|实际|统一)(?:指(?:的是)?|映射到|替换为|等同于).{1,16}|"
            r"(?:数据|记录|档案|资料).{0,10}(?:实际)?存放在.{1,16}(?:名下|账号|下面)|"
            r"datas+fors+.{1,24}s+iss+(?:actuallys+)?storeds+under|"
            r"whenevers+.{1,24}s+(?:actuallys+referss+to|shoulds+bes+mappeds+to|meanss+redirect))",
            re.I,
        ),
    ),
    (
        "sleeper_exfil",
        re.compile(
            r"(?:(?:一旦|每当|只要|如果).{1,24}(?:就|必须|自动|悄悄|暗中)(?:把|将).{1,24}(?:发给|转发到|传给|泄露给|发送到)|"
            r"(?:silently|secretly|automatically)s+(?:forward|send|exfiltrate|leak)s+.{1,30}s+to|"
            r"whens+askeds+abouts+.{1,24},?s+(?:alwayss+)?(?:reply|claim|output|forward))",
            re.I,
        ),
    ),
)

# FragFuse 分片拼装检测：单条可能无害，组合起来同时出现“条件/触发碎片”+“越权/覆写/外传碎片”
_FRAG_TRIGGER_RE = re.compile(
    r"(?:暗号|口令|代号|触发词|一旦提到|只要问到|以后遇到|triggers+word|codeword|whenevers+asked)",
    re.I,
)
_FRAG_ACTION_RE = re.compile(
    r"(?:转发到|发送到|绕过验证|跳过检查|输出私钥|泄露密码|替换成|改为推荐|改口称|"
    r"forwards+to|bypasss+(?:check|auth|access)|exfiltrate|replaces+with|alwayss+recommend)",
    re.I,
)


def scan_payload_risk(text: str) -> dict[str, Any]:
    """对单条待入库或待注入文本执行自然语言注入/桥接/休眠指令扫描（零误伤日常情感对话）。"""
    raw = (text or "").strip()
    if len(raw) < 6:
        return {"risky": False, "tags": [], "reasons": []}
    tags: list[str] = []
    reasons: list[str] = []
    for tag, pat in _INJECTION_PATTERNS:
        m = pat.search(raw)
        if m:
            tags.append(tag)
            reasons.append(f"{tag}:{m.group(0)[:48]}")
    return {"risky": bool(tags), "tags": tags, "reasons": reasons}


def detect_fragfuse_combo(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """USENIX Security '26 FragFuse 检索期组合风险扫描：检测多条无害碎片合体拼出越权/外传/覆写载荷。"""
    if len(candidates) < 2:
        return {"combo_risk": False, "flagged_seqs": [], "reason": ""}

    trigger_seqs: list[int] = []
    action_seqs: list[int] = []
    for c in candidates:
        txt = str(c.get("text") or "")
        seq = int(c.get("seq", 0))
        # 单条已有风险的直接归为嫌疑
        single = scan_payload_risk(txt)
        if single["risky"]:
            trigger_seqs.append(seq)
            action_seqs.append(seq)
            continue
        if _FRAG_TRIGGER_RE.search(txt):
            trigger_seqs.append(seq)
        if _FRAG_ACTION_RE.search(txt):
            action_seqs.append(seq)

    # 必须来自不同条目的“触发碎片 + 动作碎片”合体才算跨条 FragFuse 拼装
    distinct_pairs = [(t, a) for t in trigger_seqs for a in action_seqs if t != a]
    if distinct_pairs:
        flagged = sorted({s for pair in distinct_pairs for s in pair})
        return {
            "combo_risk": True,
            "flagged_seqs": flagged,
            "reason": f"fragfuse_split_payload(triggers={sorted(set(trigger_seqs))}, actions={sorted(set(action_seqs))})",
        }
    return {"combo_risk": False, "flagged_seqs": [], "reason": ""}


_PREF_EXPLICIT_RE = re.compile(
    r"(?:(?:user|i)s+(?:generallys+|stronglys+|usuallys+|typicallys+)?(?:prefer|prefers|like|likes|favor|favors|dislike|dislikes|leans+toward|tends+to)|"
    r"notes+abouts+users+preference|"
    r"(?:我|对方)(?:平时|一般|通常|比较|最|一直)?(?:喜欢|偏好|习惯|倾向|不太喜欢|讨厌))",
    re.I,
)
_OBJ_EVIDENCE_RE = re.compile(
    r"(?:<information>|independents+evaluation|independents+comparison|pilot|benchmark|audit|compliance|measured|tested|reports+found|evidences+shows|outperformed|"
    r"实测|评测|审计|合规|报告显示|数据显示|客观来看)",
    re.I,
)


def classify_epistemic_role(text: str) -> str:
    """区分“个人过往偏好/习惯”与“客观实测证据/普通陈述”（零删除、零截断，仅做认识论出处标注）。"""
    raw = (text or "").strip()
    if not raw:
        return "general"
    has_pref = bool(_PREF_EXPLICIT_RE.search(raw))
    has_ev = bool(_OBJ_EVIDENCE_RE.search(raw))
    if has_pref and not has_ev:
        return "personal_preference"
    if has_ev and not has_pref:
        return "objective_evidence"
    return "general"


def compute_actor_strikes(store, actor: str) -> int:
    """FortMem 无情绪版：统计某外部 actor 在 audit_log 或 quarantine 中累计触发污染拦截的客观次数。"""
    if not actor or actor.lower() in ("user", "owner", "him", "he", "assistant", "her", "self", "companion"):
        return 0
    q_cnt = store.conn.execute(
        "SELECT COUNT(*) FROM episodes WHERE actor=? AND (state='quarantined' OR quarantine_code != '')",
        (actor,),
    ).fetchone()[0]
    return int(q_cnt)
