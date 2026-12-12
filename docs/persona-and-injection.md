# 动态人设四层模型与 Segment 3 极简相关性门控注入设计

> 对应模块：`stillwater/persona_ledger.py`、`stillwater/injection_gate.py`、`stillwater/context_compiler.py`、`stillwater/consolidator.py`

## 1. 为什么将动态人设升级为四层正交模型？

对照人格心理学经典框架（McAdams 三层模型 *Actor / Agent / Author*、Mischel & Shoda *CAPS* / EMNLP 2026 *Persona-CAPS*、Conway *Self-Memory System*），仅靠 `CONTRACT + PORTRAIT` 存在四个结构性缺口：
1. 缺少可检索、可审计的**情境—行为条件签名（CAPS）**；
2. 双方自然长出的称呼、梗与默契无法放入被 I8 锁死的 `PORTRAIT`；
3. 缺少从 L0 真实对话中离线发现候选的演化闭环（仅靠手动 API 仍是静态账本）；
4. 如果把所有人设与待办每轮全量注入，会造成人设过载与待办霸屏。

Stillwater 现行四层正交模型（严守 I1–I8 零浮点、零情绪分、零静默演化）：
- **Layer 1 · 核心底色与硬核契约（`base_role_card + CONTRACT`）**：常驻 Segment 1 静态前缀（享 97%+ KV Cache 复用），只增不改、同域冲突拦截（I3）。
- **Layer 2 · 情境—行为签名（`CAPS`）**：声明式、第一人称的 `if-situation → then-habit` 习惯条文，挂接真实 L0 `evidence_seq`，**平时为 0，仅在命中当前语境时按需浮现进 Segment 3**。
- **Layer 3 · 对方显式画像与双方关系默契（`PORTRAIT + RELATIONAL + narrative_milestones`）**：`PORTRAIT` 严守 I8（仅 `his_explicit_statement`）；`RELATIONAL` 独立承接双方共同互动长出的称呼、默契与习惯，不再被 I8 误杀。
- **Layer 4 · 离线只读候选发现（`SleepConsolidator → discover_candidates()`）**：仅在睡眠巩固时从高频复现的真实 L0 原话中提炼 `candidate`，**绝不自动生效**，必须经 `confirm()` 显式签署才转正（严守 I2）。

## 2. Segment 3 极简相关性门控注入（为什么放弃“硬意图分类 + 固定槽位配额”？）

现代大模型在 **干净、精炼、来源清晰的小集合（5–8 条、<1,200 字）** 中，天然擅长自己完成细粒度的轻重权衡；真正让模型翻车的是**无条件倾倒带来的噪声与任务抢戏**（例如无关待办占掉 42% 系统字符），以及**硬规则意图分类器在复合句上的误杀**（例如“今天累瘫了，顺便问下我是不是还欠你书评？”——硬判为情感回合就会误杀待办）。

因此，`stillwater/injection_gate.py` 采用极简收敛策略：
1. **三段职责不变**：Segment 1 静态前缀（~15%）与 Segment 2 近端逐字对话流（~70%）保持 100% 稳定，只治理 Segment 3 动态尾注（~15%）。
2. **非原话类一律“默认 0，相关性触发”**：`CAPS` 习惯、`RELATIONAL` 默契、未完约定默认全部为 0；只有关键词/语境真实命中当前用户消息（或约定 24h 内临期）时才按需注入 1–2 条。
3. **原话保底与 U 型位置排布**：L0 召回原话永远享有优先权（内部执行回合去重 + 终审 30%/60% 自产配额），排在习惯与约定之后、最紧邻用户本轮消息的位置，确保事实锚定表达而非规则压过事实。
4. **描述性封装（C08）**：全部采用第一人称回忆/习惯口吻（【我平时的习惯】【我们之间的默契】【顺手想起的旧话】），绝不替她下结论、绝不限制主体性。
