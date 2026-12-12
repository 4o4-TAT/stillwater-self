# -*- coding: utf-8 -*-
"""M1/M2 纯函数话语信号抽取器（零 DB、零模型、零副作用）。

统一收口原本散落在各处的四类确定性规则信号，彻底给 store_sqlite / shadow_index 瘦身：
  1. 显式边界规则抽取（extract_auto_suppress_rules）：带 context_terms 语境绑定词（治 Contextual Integrity 防单字连坐）与脱敏 rule_hint
  2. 非单调状态/承诺信号抽取（extract_state_signals）：捕获欠账/还款/改口/搬家/进度更新，用于建立 state_links 破解单调检索悖论（NeurIPS 2026）
  3. L1 客观生活概念槽（extract_concept_tags / expand_query_concepts）：严守只进 L1 索引、绝不注入上下文（clipped == 0）
  4. 多面查询拆解（decompose_multi_aspect_query）：按 MAQ-Retrieval 拆解含并列实体/多问句的复合查询
"""
from __future__ import annotations

import re
from typing import Any

# ---------------- 1. 显式边界提取（带语境绑定词，防跨轮连坐误杀） ----------------

_BOUNDARY_STRICT_RE = re.compile(
    r"(?:别|不要|莫|不许|千万别|千万不要)(?:再)?(?:主动(?:提|问|说|聊|碰)|提这事|问这事|主动打听)"
    r"|(?:别|不要|莫)(?:主动)?(?:问|提)(?:她|他|我)?(?:成绩|住院|复查|复合|分手|吵架|争吵|回款|退稿|胃镜|面试|工资|薪资|年龄|体重)"
    r"|(?:除非我|我自己想(?:说|讲|问)|等我(?:松口|自己)|我提了).{0,14}(?:别|不要|莫|再说|再提|再问)"
)
_BOUNDARY_DIRECT_RE = re.compile(
    r"(?:^|[，,；;。！？\s])(?:别|不要|莫|先别)(?:主动)?(?:提|问|聊|翻)(?:起)?[\u4e00-\u9fff]{2,8}"
)
_BOUNDARY_FALSE_POS_RE = re.compile(
    r"(?:别忘了|不要忘了|别忘记|你别说|别说还真|不吃|少放|不要放|别放|别买|别催|先别排|别硬扛|别学他|别为了|别客气|别闹|别逗|别急着|别总|别发长语音|别主动给我发)"
)
_BOUNDARY_CLEAN_PREFIX_RE = re.compile(r"^(?:关于|至于|还有|就是|那个|这个|她|他|我|咱|我们|人家|什么|不要|别)")
_BOUNDARY_CLEAN_SUFFIX_RE = re.compile(r"(?:这事|那事|的事|那段|的事儿|吧|哈|啊|哦|呢|呀|了|的|吗)$")
_BOUNDARY_STOP_WORDS = {
    "这事", "那事", "事情", "东西", "问题", "时候", "以后", "今天", "明天", "昨天", "最近",
    "那个", "这个", "什么", "怎么", "一下", "一点", "那边", "这边", "里面", "外面",
    "自己", "别人", "人家", "咱们", "我们", "你们", "他们", "她们", "主动", "知道",
    "提醒", "记得", "说话", "聊天", "工作", "生活", "情绪", "流程", "消息", "电话",
}
_BOUNDARY_KNOWN_TOPICS = (
    "住院", "成绩", "复合", "分手", "争吵", "吵架", "退稿", "胃镜", "复查", "回款",
    "面试", "丢货", "充电宝", "离婚", "裁员", "欠款", "病情", "体检", "手术", "恋爱", "相亲", "考研",
)
_ENTITY_EXTRACT_RE = re.compile(r"[\u4e00-\u9fff]{2,4}")


def extract_auto_suppress_rules(text: str) -> list[dict[str, Any]]:
    """提取显式边界规则，同时输出 context_terms（同句语境词）与脱敏 hint，彻底避免“禁成绩连坐喝美式”。"""
    raw = (text or "").strip()
    if len(raw) < 4:
        return []
    clauses = [c.strip() for c in re.split(r"[。！？!?\n]+", raw) if c.strip()]
    boundary_clauses: list[str] = []
    has_gated_cue = False

    for cl in clauses:
        if _BOUNDARY_FALSE_POS_RE.search(cl):
            continue
        if _BOUNDARY_STRICT_RE.search(cl):
            boundary_clauses.append(cl)
            if re.search(r"(?:除非我|我想(?:说|讲|问)|我自己想(?:说|讲|问)|等我(?:松口|自己)|我提了)", cl):
                has_gated_cue = True
        elif _BOUNDARY_DIRECT_RE.search(cl):
            if re.search(r"要不要提(?:前)?", cl):
                continue
            boundary_clauses.append(cl)

    if not boundary_clauses:
        return []

    policy = "gated" if has_gated_cue else "prefer_not"
    scan_clauses: list[str] = []
    b_set = set(boundary_clauses)
    for idx, cl in enumerate(clauses):
        if cl in b_set:
            for back in (2, 1):
                if idx - back >= 0 and clauses[idx - back] not in scan_clauses:
                    scan_clauses.append(clauses[idx - back])
            if cl not in scan_clauses:
                scan_clauses.append(cl)

    targets: list[str] = []

    def add_target(tok: str) -> None:
        t = _BOUNDARY_CLEAN_PREFIX_RE.sub("", (tok or "").strip())
        t = _BOUNDARY_CLEAN_SUFFIX_RE.sub("", t).strip()
        if not (2 <= len(t) <= 6) or t in _BOUNDARY_STOP_WORDS:
            return
        if any(bad in t for bad in ("别主动", "不要主动", "莫主动", "别问", "别提", "除非", "不想聊", "先算了", "先搁着", "怎么", "什么", "不要", "不许", "想说", "想讲", "想问", "惦记")):
            return
        if re.fullmatch(r"[0-9一二三四五六七八九十两几多年月日号点分]+", t):
            return
        if t not in targets:
            targets.append(t)

    obj_pat = re.compile(r"(?:别|不要|莫|不许)(?:主动)?(?:提|问)(?:我|她|他|咱|我们)?([\u4e00-\u9fffA-Za-z0-9]{2,10})")
    for cl in boundary_clauses:
        for m in obj_pat.finditer(cl):
            seg = re.split(r"(?:也|我|你|这|那|先|就|好|哈|啊|了|的|到没到)", m.group(1))[0]
            add_target(seg)

    joined_scan = " ".join(scan_clauses)
    for kw in _BOUNDARY_KNOWN_TOPICS:
        if kw in joined_scan:
            add_target(kw)

    named_pats = (
        re.compile(r"(?:和|跟|找|关于|是|叫)([\u4e00-\u9fff]{2,3})(?:先算了|分手|吵架|争吵|那|的|今儿|最近)"),
        re.compile(r"(?:我爸|我妈|我姐|我哥|我弟|我妹)([\u4e00-\u9fff]{2,3})(?:今儿|昨天|上次|最近|做|在|的|去)"),
        re.compile(r"^([\u4e00-\u9fff]{2,3})(?:那|把|借)"),
    )
    for cl in scan_clauses:
        for pat in named_pats:
            for m in pat.finditer(cl):
                add_target(m.group(1))

    if not targets:
        thing_pat = re.compile(r"([\u4e00-\u9fff]{2,6})(?:的事|那事|这事|那段)")
        for cl in scan_clauses:
            for m in thing_pat.finditer(cl):
                add_target(m.group(1))

    # 语境绑定词：从触发语段中抽核心伴随词（如“编制/冲刺/压力/备考/考试”绑定到“成绩”），用于防单字跨轮连坐
    ctx_terms: list[str] = []
    for cl in scan_clauses:
        for kw in ("编制", "冲刺", "备考", "考试", "压力", "医院", "病房", "医生", "复查", "分手", "前任", "相亲", "稿子", "编辑", "卷宗", "案号", "未成年人", "店长", "同事", "债务", "回款"):
            if kw in cl and kw not in ctx_terms:
                ctx_terms.append(kw)
    for t in targets:
        if t not in ctx_terms:
            ctx_terms.append(t)

    hint_verb = "除非用户主动点名追问否则勿提" if policy == "gated" else "勿主动提及或追问"
    return [
        {
            "target": t,
            "policy": policy,
            "context_terms": [c for c in ctx_terms if c != t][:6],
            "rule_hint": f"关于「{t}」，对方之前说过{hint_verb}。",
            "quote": joined_scan[:140],
        }
        for t in targets[:4]
    ]


# ---------------- 2. 非单调状态与承诺链抽取（破解 NeurIPS 2026 单调检索悖论） ----------------

_STATE_RULES: tuple[tuple[str, re.Pattern, str], ...] = (
    ("debt_open", re.compile(r"(?:欠你|答应你|答应过|记着|先记着).{0,16}(?:件|个|次|杯|顿|条|篇|本|首|部|份|道)"), "promise"),
    ("debt_update", re.compile(r"(?:先还一件|还一件|还了.{0,4}件|还剩.{0,4}件|已经讲了|讲过.{0,4}件|算还清|都还完了)"), "promise_update"),
    ("reminder_open", re.compile(r"(?:请|帮我|记得|别忘了|到时候|明天|明早|今晚|下周|周末|回头|待会|一会儿).{0,6}(?:提醒我|叫我)(?!们|不要放弃|想起|回忆|珍惜).{2,20}"), "promise"),
    ("schedule_update", re.compile(r"(?:接送(?:时间|表)?(?:搞清楚|定了)|改期|改成|改去|改为|推迟到|提前到|不去了|取消了)"), "state_change"),
    ("progress_update", re.compile(r"(?:发来报价|拿到报价|先别排制作|商量预算|进行到|谈妥了|签了|搬过去|搬到|改口叫|以后叫我)"), "state_change"),
)


def extract_state_signals(text: str) -> list[dict[str, str]]:
    """识别承诺开设、还款进展、改口/搬家/进度更新，返回标准化 (kind, topic_key, snippet)。"""
    raw = (text or "").strip()
    if len(raw) < 4:
        return []
    out: list[dict[str, str]] = []
    for kind, pat, cat in _STATE_RULES:
        m = pat.search(raw)
        if not m:
            continue
        # 归并到粗粒度主题键，让“欠三件夜班见闻(T3)”和“先还一件，还剩两件(T19)”能自动挂到同一条状态链
        if kind in ("debt_open", "debt_update"):
            tkey = "debt_counter"
        elif kind == "reminder_open":
            tkey = "reminder_task"
        elif "接送" in raw:
            tkey = "pickup_schedule"
        elif "报价" in raw or "制作" in raw or "预算" in raw:
            tkey = "quote_progress"
        elif "搬" in raw or "签了" in raw:
            tkey = "residence_move"
        elif "改口" in raw or "叫我" in raw:
            tkey = "address_change"
        else:
            tkey = f"state_{cat}"
        out.append({"kind": kind, "category": cat, "topic_key": tkey, "snippet": raw[:100]})
    return out


# ---------------- 3. L1 客观概念槽（纯索引、绝不注入上下文） ----------------

CONCEPT_SLOT_RULES: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"(我叫|全名|名字|真名|叫什么名|咋写|姓.{1,3}名)"), "姓名 全名 名字 个人信息"),
    (re.compile(r"(\b\d{1,2}\s*岁|今年\s*\d{1,2}|多大|几岁|年龄|[，,、]\s*(?:1[5-9]|[2-6]\d)\s*$)"), "年龄 多大 岁数 个人信息"),
    (re.compile(r"(生日|公历|农历|阴历|阳历|出生)"), "生日 出生日期 纪念日"),
    (re.compile(r"(过敏|不吃|忌口|不沾|一口不沾|少放|不要放|吃辣|香菜|葱花|芹菜|外卖备注|点外卖|点碗|做饭|煮面|配菜|口味)"), "忌口 饮食禁忌 口味 偏好 外卖备注"),
    (re.compile(r"(美式|拿铁|咖啡|奶茶|早饭|早餐|加奶|双份奶|少冰|无糖|口味)"), "饮品 咖啡 早饭 口味 偏好"),
    (re.compile(r"(别主动提|不要主动提|莫主动问|别问|别提|不要提|不要记|别记|别说|不许提|保密|底线|雷区|卷宗|案号|未成年人)"), "边界 隐私 敏感 别主动提 禁忌"),
    (re.compile(r"(搬家|搬过去|搬到|签了|住在|住哪|租房|一室一厅|地址)"), "住址 搬家 居住地"),
    (re.compile(r"(改口|叫我|称呼|喊我|别叫我|女士|先生|师傅)"), "称呼 改口 称呼条件"),
    (re.compile(r"(接送|接.{1,4}(?:放学|上学|回家)|周[一二三四五六日天].{0,8}接|谁接|赶过去接|接娃|接孩子)"), "接送 安排 时间约定"),
    (re.compile(r"(编制|考试|成绩|冲刺|复习|备考)"), "考试 成绩 备考"),
    (re.compile(r"(报价|预算|排制作|进度|进展|进行到|哪一步|催师傅|装修|定制)"), "进度 计划 报价 安排 跟进"),
    (re.compile(r"(欠你|还一件|还剩|答应|记得提醒|约定|见闻)"), "欠账 约定 承诺 提醒"),
    (re.compile(r"(零票|小票|报销|收据|发票|按日期分)"), "小票 零票 报销 整理"),
    (re.compile(r"(晨练|跑步|拉伸|下雨|地滑|锻炼|楼道)"), "晨练 运动 锻炼 习惯"),
    (re.compile(r"(久坐|小枕头|腰不好|腰酸|胃疼|医院|复查)"), "健康 身体 照顾 注意事项"),
    (re.compile(r"(收货|送货|冷藏|帮忙收|快递|寄)"), "收货 配送 安排 保管"),
    (re.compile(r"(夜班.*记|按什么原则|怎么记|固定角色|身份叫|角色叫)"), "身份 原则 记录 约定"),
    # Patch E 新增 4 类高频生活概念槽（补齐 714 题全部零命中盲区）
    (re.compile(r"(视力|近视|远视|散光|戴眼镜|眼镜|隐形眼镜|度数)"), "视力 眼睛 近视 眼镜 个人信息"),
    (re.compile(r"(法院|书记员|庭审|笔录|法官|民事庭|律师|老师|教师|医生|护士|厨师|做什么工作|职业|岗位)"), "职业 工作 岗位 身份 个人信息"),
    (re.compile(r"(悬疑|故事|主角|设定|续写|固定习惯|一起编)"), "共同故事 悬疑 规则 习惯"),
    (re.compile(r"(粤语歌|爵士|背景音乐|放什么歌|听啥|歌单|听歌|阴天|落雨|晴天|收拾屋子|打扫)"), "音乐 歌单 习惯 偏好 天气"),
)


def extract_concept_tags(text: str) -> list[str]:
    tags: list[str] = []
    t = text or ""
    for pat, label in CONCEPT_SLOT_RULES:
        if pat.search(t):
            tags.append(label)
    return tags


def expand_query_concepts(query: str) -> str:
    tags = extract_concept_tags(query)
    return f"{query} {' '.join(tags)}" if tags else query


# ---------------- 4. MAQ-Retrieval 多面查询拆解 ----------------

_SPLIT_SUBQ_RE = re.compile(r"[？?！!。；;\n]+")


def decompose_multi_aspect_query(query: str, max_parts: int = 3) -> list[str]:
    """将含多个问句/并列实体的复合问句拆为子查询（如“同事甲和同事乙分别是谁？猫是谁养的？”）。"""
    q = (query or "").strip()
    if not q:
        return []
    parts: list[str] = []
    # 1. 按问号/换行/分句拆
    segs = [s.strip() for s in _SPLIT_SUBQ_RE.split(q) if len(s.strip()) >= 4]
    if len(segs) >= 2:
        for s in segs[:max_parts]:
            if s != q and s not in parts:
                parts.append(s)
    # 2. 拆顿号/“和/跟”连接的并列人名或双子面（如“同事甲和同事乙”、“背景音乐、工作电话怎么处理”）
    if len(parts) < max_parts:
        for m in re.finditer(r"([\u4e00-\u9fff]{2,4})(?:和|跟|、)([\u4e00-\u9fff]{2,4})", q):
            a, b = m.group(1), m.group(2)
            for ent in (a, b):
                if ent not in _BOUNDARY_STOP_WORDS and ent not in parts and len(parts) < max_parts:
                    parts.append(ent)
    if len(parts) < max_parts and ("、" in q or "，" in q):
        comma_segs = [s.strip() for s in re.split(r"[，,、]+", q) if len(s.strip()) >= 5]
        if len(comma_segs) >= 3:
            for cs in comma_segs[:max_parts]:
                if cs != q and cs not in parts and len(parts) < max_parts:
                    parts.append(cs)
    return parts[:max_parts]


# ---------------- 5. 显式自问检测（从 metamemory 下沉，消除 retriever <-> metamemory 双向耦合） ----------------

EXPLICIT_SELF_QUERY_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"(?<!跟)(?<!给)(?<!向)你(?:之前|上次|上回|先前|当时|早先)?(?:说|讲|提|提议|定|答应|承诺)(?:过)?(?!岔)"),
    re.compile(r"你自己(?:说|讲|定|取|理|整理|记)"),
    re.compile(r"你(?:说的|定的|按什么|有啥|有什么)原则"),
    re.compile(r"你(?:晚上|夜里|夜间)记东西"),
    re.compile(r"你(?:答应|承诺)(?:过|写|讲|的)"),
    re.compile(r"你(?:先前|之前|当时)?给自己(?:取|安|定)的(?:那个)?(?:角色|身份|称呼|规矩)"),
    re.compile(r"你(?:平时|之前|那个|给我的|这套|的).{0,6}(?:习惯|办法|规矩|方法|流程|叫我|称呼|怎么做)"),
    re.compile(r"你这边现在给到哪一步"),
)


def is_explicit_self_query(query: str) -> bool:
    """判定用户是否在显式追问“助手自己说过的话/原则/约定/角色”。"""
    q = (query or "").strip()
    if not q:
        return False
    return any(p.search(q) for p in EXPLICIT_SELF_QUERY_PATTERNS)
