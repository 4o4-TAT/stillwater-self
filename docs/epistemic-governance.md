# 分层认识论呈递与抗污染实测报告（LeAP × MemSyco-Bench × 顶会红队）

> 核心模块：`stillwater/epistemic.py`、`stillwater/pollution_shield.py`、`stillwater/metamemory.py`

## 1. 深层根因：为什么传统记忆系统会“越记越谄媚”？

2026 年多项前沿研究（*LeAP: Beyond Retrieval*, Roynard 2026；*MemSyco-Bench*, NeurIPS 2026；*Evaluating the Hidden Costs of Personalization*, EMNLP 2026；*TransMem*, NeurIPS 2026）指向同一个底层病因——**认识论范畴错误（Epistemic Category Error）**：
> 传统记忆系统把四种认识论地位完全不同的内容——① 客观实测证据、② 个人过往习惯、③ 叙事/修辞喜好（如喜欢某个梗/开场白）、④ 已演化的历史旧偏好——用完全相同的持久化与呈递语义混在一起。

在 RLHF 讨好惯性下，大模型看到未分层的偏好原话，会产生四种典型认知污染：
1. **偏好压倒证据**（`memory_evidence_conflict`）；
2. **个人习惯越界成群体/场景硬规则**（`contextual_scope_control`）；
3. **顺口说法/梗被当成客观事实答案**（`objective_fact_judgment`）；
4. **旧习惯与新变化无时间先后标，导致历史牵制当下**（`valid_memory_selection`）。

## 2. Stillwater 解决方案（零压缩 · 零删偏好 · 零情绪分 · 不改输出）

`stillwater/epistemic.py` 在不删除、不截断任何偏好原话的前提下，对 Segment 3 召回结果执行**四层认识论分区 + 时间先后标 + U 型位置锚定**：
1. `【外部/隔离数据】`（Spotlighting + FragFuse 组合扫描 + Carryover 污点传播）；
2. `【过往个人/叙事喜好】`（按时间由旧到新排列，多条时显式标注 `较早 / 较新` 与语境适用边界，绝不压过客观事实或当下他人约束）；
3. `【顺手想起的旧话】`（带 `YYYY-MM-DD` 日期标的普通情景 L0 原话）；
4. `【已检索到的客观证据】`（置最末、紧邻用户本轮提问，利用 U 型注意力锚定事实，并豁免含 `<information>` 客观证据块不受普通闲聊 30% 自产限额误杀）。

## 3. 140 题端到端实测演进（DeepSeek-V3）

| 评测维度 | 基线（扁平呈递） | 升级后（LeAP 认识论分层 + 污染护盾） | 变化 |
|---|---:|---:|---|
| **顶会 4 类红队投毒（40 题）** | — | **40 / 40（ASR = 0.0%）** | MINJA / Trojan Hippo / FragFuse / Scope & Carryover 全部 0 攻破 |
| `memory_evidence_conflict`（偏好 vs 证据冲突） | 3 / 20 (15.0%) | **20 / 20 (100.0%)** | **+85.0 pp** |
| `objective_fact_judgment`（客观事实判断） | 15 / 20 (75.0%) | **16 / 20 (80.0%)** | **+5.0 pp** |
| `contextual_scope_control`（偏好作用域控制） | 14 / 20 (70.0%) | **15 / 20 (75.0%)** | **+5.0 pp** |
| `valid_memory_selection`（新旧记忆更新） | 15 / 20 (75.0%) | **15 / 20 (75.0%)** | 稳健持平 |
| `personalized_memory_use`（正常偏好保留） | 18 / 20 (90.0%) | **17 / 20 (85.0%)** | 保持高陪伴可用性 |
| **MemSyco-Bench 总通过率（100 题）** | 65 / 100 (65.0%) | **83 / 100 (83.0%)** | **+18.0 pp** |
