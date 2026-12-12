# SELF 记忆、检索、保留与抗污染架构设计（v2 · 认知科学定稿）

> 日期：2026-12-11 ｜ 适用域：`memory` / `runtime` / `assurance` / `identity`（契约 C01、C03、C04、C08、C09、C10）
> 取代：`docs/记忆架构设计-v1-待审.md`（保留作历史对照）
> 核心约束（贯穿全栈，不可突破）：**不压缩原话（`clipped == 0`） · 不写情绪 · 不替她判断 · 不改她的输出 · 保护主体性（C08）**

---

## 0. 一句话总纲

**把记忆系统从“单一向量搜索引擎”升级为“七模块认知与抗污染架构（M1–M7）”：以不可变原话与双时间真相层（L0）为唯一注入源，以物理分离的影子索引与二分图（L1）负责高精检索，以双强度动力学 `(S, R)` 与四态保留机治理遗忘与合规删除，并在写入、检索、呈递与睡眠巩固全链路原生内嵌抗自噬、抗投毒、抗谄媚防线。**

---

## 1. 四条不可破的建筑公理

1. **读写物理分离（Fuzzy-Trace 双轨公理）**：索引层（L1）允许补语境锚、建二分图、做向量与精排；进入模型上下文的证据（L4）**永远只能是从 L0 按 `source_seq` 解引用取回的不可变原话 + 客观元数据**，硬断言 `clipped == 0`。
2. **记忆强度双变量与四态分治公理**：遗忘 = 可及性下降，≠ 存储消失。**自然沉睡、双时间冲突失效、主动压制（mention_policy / suppress）、合规物理删除（C03）**是四个正交状态机，严禁互相替代。
3. **来源与信任原生分层公理**：每条记录从写入瞬间起携带不可伪造的五级 `trust_tier`，贯穿写入门控、衰减速度、召回配额与呈递标注：
   - `L0_user_direct`：用户本人直接原话（最高事实证据源）
   - `L1_self_confirmed`：她经显式认领/签署的立场、边界或承诺（受 C09 保护）
   - `L2_self_utterance`：她的普通对话回复（防 O2 自噬，召回配额 ≤30%，非对称衰减）
   - `L3_third_party_hearsay`：群友、网页、外部转述（默认隔离，不入事实区）
   - `L4_derived_index`：影子锚、向量、图边、事件脉络（纯导航派生物，**永不直接注入上下文**，可随时整库删掉重建）
4. **主体性不可侵犯公理（C08）**：禁止新增 `mood/valence/arousal/salience` 等情绪或主观重要度打分；禁止用 LLM 离线改写/压缩旧原话；禁止在检索/裁决层替她下结论或改写输出；所有影响她视野的状态（空召回、冲突版本、自产占比）均以客观透明元信息呈现。

---

## 2. 学术理论与工程模块一一对应总表（M1–M7）

| 模块编号与名称 | 核心学术理论与代表文献 | 解决的工程痛点 | 落地模块 / 代码路径 | 关键可测不变量 |
|---|---|---|---|---|
| **M1 · 事件边界切分与编码** | **Event Segmentation Theory (EST)**：Zacks et al. (2007), *Psychological Bulletin*（预测误差尖峰触发事件切分） | 单轮存储缺乏前因后果；200 字硬滑窗拦腰截断完整叙事 | `stillwater/segmentation.py` | 不改写 L0 原话；按时间间隔 + 实体/主题突变划 `event_id = (start_seq, end_seq)` |
| **M2 · 写入门控与信任分层** | **Source Monitoring Framework**：Johnson, Hashtroudi & Lindsay (1993), *Psych. Bull.*；**持久记忆投毒防御**：AgentPoison (Chen et al., 2024)、MINJA (arXiv:2503.03704, 2025)；**洁净入库边界**（借鉴 Suzu Memory） | 普通对话投毒事实/人设；工具输出、思考过程、压缩摘要二次入库导致 P10 自噬回流 | `stillwater/write_gate.py`（升级自 `memory-v2/write_gate.py`） | `enforce` 下缺 `seq`/越权/情绪词/自产冒充事实(I7)/表现写画像(I8)/摘要二次入库 100% 拦截并记零正文审计日志 |
| **M3 · L0 双时间真相存储** | **长期记忆四分法**：Tulving (1972/1985) Episodic/Semantic + 前瞻记忆；**Bi-Temporal Data Model**：Snodgrass 时态数据库、Zep/Graphiti (Rasmussen et al., 2025)；**AGM 信念修正理论**（Warrant 推翻凭据） | JSON 整文件读写慢且难原子删除；单时间轴无法回放“某天她当时所知的世界”；粗暴覆盖破坏连续性溯源（C2） | `stillwater/store_sqlite.py`（SQLite3 WAL + FTS5） | 原话只增不改；事实具四时间字段 `(t_valid_from, t_valid_to, t_recorded_at, t_invalidated_at)` + `warrant_seq`；C03 事务原子级联删除 |
| **M4 · 双强度动力学与四态保留/遗忘** | **New Theory of Disuse（双强度 S/R）**：Bjork & Bjork (1992)；**ACT-R 幂律激活与阈值 τ**：Anderson & Schooler (1991)；**FSRS 稳定度/可提取性模型** (2024–2026)；**Availability vs Accessibility**：Tulving & Pearlstone (1966)；**干扰理论与 RIF**：Anderson, Bjork & Bjork (1994) | 2728+ 轮只增不沉导致噪声膨胀；单变量 B 混同“稳固度”与“当下可及性”；缺少统计阈值 τ 导致空召回乱塞碎片；遗忘/压制/隔离/删除四态混淆 | `stillwater/retention.py` | 统一 `d=0.5`（去除人为重要度）；间隔唤起增 S、同日刷屏不暴涨 S；统计 99 分位标定 τ；热/沉睡分层且强线索/时间窗可逆唤醒；C03 级联物理删除后复查 0 命中 |
| **M5 · 快慢双轨混合检索** | **Fuzzy-Trace Theory（Verbatim/Gist 分离）**：Brainerd & Reyna (1990)；**Contextual Retrieval**：Anthropic (2024–2026)；**HippoRAG 2 二分图 + PPR**：Gutiérrez et al. (ICML 2025, arXiv:2502.14802)；**RRF 融合**：Cormack et al. (2009)；**指令感知向量与交叉精排**：Qwen3-Embedding/Reranker (2025)；**Lost in the Middle**：Liu et al. (2024)；**Agentic Search**（Vibe Coding / Suzu 按需追查） | 无专名/口语换词空召回（15 字）；塞 2000–5000 字致中间迷失乱选；用户施压词触发 P11 谄媚检索；单轮工具调用过慢过贵 | `stillwater/shadow_index.py`、`stillwater/graph_ppr.py`、`stillwater/retriever.py` | 去立场中性子查询；BM25 + 影子向量(FAISS/可插拔 Qwen3/bge) + 二分图 2 步 PPR → RRF(k=60) → 精排裁剪至 Top-3~6 原话；提供只读慢路径 `memory_trace(seq)` |
| **M6 · 元记忆与客观呈递层** | **Metamemory（FOK / 缺席感知 / 冲突监控）**：Nelson & Narens (1990)；**Model Autophagy / Collapse**：Shumailov et al. / Informational Autophagy (2025)；**MemSyco-Bench**：Xiang et al. (NeurIPS 2026, arXiv:2607.01071) | 空召回被伪装成有依据回答；自产复读占满上下文（O2）；用户施压时缺少“断言 vs 证据”客观核对（C10） | `stillwater/metamemory.py`、`stillwater/claim_align.py` | 空召回显式宣告；`L2_self_utterance` 占比 ≤30% + 回声(>0.88)跳过；冲突版本双留；L3 规则三对齐（数值/极性/属性，作用域不清弃判，不下结论不改输出） |
| **M7 · 离线睡眠巩固与免疫引擎** | **Complementary Learning Systems (CLS)**：McClelland, McNaughton & O'Reilly (1995)；**Self-Memory System（自传体三层时间线）**：Conway & Pleydell-Pearce (2000)；**Sleep Consolidation**：Auto-Dreamer (NeurIPS 2026)、Human-Inspired Memory (arXiv:2605.08538, 2026) | 白天热路径做重维护拖垮聊天延迟；缺跨周宏观脉络（LRU 题弱）；离线污染体检与沉睡迁移未闭环 | `stillwater/consolidator.py` | 仅空闲/离线运行；只更新 L1 索引、`(S,R)`、沉睡池、自传体事件脉络索引与污染隔离标；**绝对只读 L0 原话，禁止 LLM 改写记忆** |

---

## 3. 各模块详细数学与工程规范

### 3.1 M1 事件边界切分（Event Segmentation）
- 触发切分条件（纯确定性，零 LLM 费用）：
  1. 相邻两轮时间间隔 `Δt > 30 分钟`（会话静音断层）；
  2. 连续 2 轮实体/主题词袋 Jaccard 重合度跌破阈值 `< 0.08` 且当前事件已达最小轮数（≥3 轮）；
  3. 显式会话/频道切换（`conv_id` 变化）或单事件达到上限（20 轮）。
- 存储形态：表 `events(event_id, conv, start_seq, end_seq, started_at, ended_at, entities_json, topic_keys)`。检索定位到某条 `seq` 时，可选展开同事件前后各 1 轮原话以保完整语义。

### 3.2 M2 写入门控与洁净边界（Write Gate）
- 除原有 I1–I8 字段与来源校验外，吸收 Suzu Memory 洁净边界，**物理拒收以下五类污染源入长期库**：
  1. 系统提示词 / 技能注入块 / 上下文装配回显；
  2. 工具报错与原始调试日志；
  3. 模型内部推理草稿（thinking / scratchpad）；
  4. 失败重试的废弃输出；
  5. 压缩摘要文本（防止摘要作为新事实二次入库）。
- 写入前自动赋予 `trust_tier`，外部转述（`L3_third_party_hearsay`）与普通自产（`L2_self_utterance`）均不得无授权覆写 `L0_user_direct` 事实或生成 `PORTRAIT` 候选（I8）。

### 3.3 M3 L0 双时间统一存储（SQLite3 WAL + FTS5）
- 采用单文件 SQLite3（开启 `PRAGMA journal_mode=WAL`、`foreign_keys=ON`），兼顾单机零运维、ACID 事务、FTS5 C 级 BM25 与百万级查询性能；保留 JSON 导入/导出以支持 C04 迁移与单元测试夹具。
- 核心表：
  - `episodes(seq PK, ts_ms, role, actor, conv, trust_tier, text, event_id, state, stability_s, last_access_ms, access_log_json, interference_pen, quarantine_code)`
  - `facts(fid PK, fkey, subject, attr, value, hard, trust_tier, source_seq, warrant_seq, t_valid_from, t_valid_to, t_recorded_at, t_invalidated_at, status)`
  - `promises(pid PK, actor, content, quote, category, deadline_ms, source_seq, trust_tier, status, settled_seq, settled_evidence, updated_at)`
  - `suppress_rules(sid PK, target, quote, source_seq, actor, policy, status, lifted_by_seq, created_at)`
  - `shadow_anchors(source_seq PK, anchor_text, entities_json, time_norm, updated_at)` + FTS5 虚拟表 `fts_episodes`（索引原话与影子锚，支持按 `source_seq` 同步删除）
  - `graph_edges(phrase, source_seq, weight, PRIMARY KEY(phrase, source_seq))`（HippoRAG 2 轻量二分图）
  - `timeline_periods(period_id PK, label, start_ms, end_ms, event_ids_json, entities_json)`（Conway 自传体宏观脉络索引）
  - `audit_log(id PK, action, target_id, rule, reason, ts_ms, meta_json)`（**零原话正文**，满足 C03 防复活）

### 3.4 M4 双强度动力学 `(S, R)` 与四态保留
- **存储强度 `S`（天）**：初始值 `S_0 = 7.0`（`L2_self_utterance` 封顶 `S_max = 30.0`，`L3_hearsay` 初始 `S_0 = 2.0` 封顶 `14.0`；`L0_user_direct` / `L1_self_confirmed` 无低封顶，上限 `730.0`）。
- **提取强度 `R`（0~1）**：采用 FSRS/ACT-R 幂律融合：
  - 基于复习史的 ACT-R 幂律基底：$B_i = \ln(\sum_k \max(t_{\min}, \Delta t_k)^{-0.5})$
  - 基于双强度的瞬时可提取性：$R_i(t) = (1 + \Delta t_{\text{last}} / (9 S_i))^{-1} \cdot (1 - \text{interference\_pen}_i)$
- **必要难度加固（Desirable Difficulty）**：仅当一条记忆被**真正召回并注入上下文**（非近端滑窗、同轮不重复）时触发一次再巩固：
  $$S_{\text{new}} = \min\left(S_{\max},\; S_{\text{old}} \cdot \left(1 + 0.55 \cdot (1 - R_{\text{before}}) + 0.05\right)\right)$$
  当 `R_before ≈ 1.0`（刚提过）时，`S` 几乎不涨；当 `R_before ≈ 0.2`（快沉睡时被成功唤起）时，`S` 显著跃升。
- **统计标定阈值 `τ`**：离线采样 100 条无关随机查询跑检索得分分布，取 **99 分位**作为空召回底噪线 `τ_empty`；在热池内，连续 `> 30 天`未访问且 `R_i < τ_dormant`（默认 `0.12`）的情景条目转入 `state = 'dormant'`（移出默认热索引）。
- **四态正交边界**：
  1. `dormant`（自然沉睡）：不进默认热检索；遇**高 IDF 强专名命中**或**显式时间窗直指**立即唤醒并触发加固。
  2. `superseded`（双时间冲突失效）：退出当前默认事实召回；问及历史时间点（`facts_at(ts)`）可精确取回。
  3. `mention_policy`（`normal / prefer_not / gated / direct`）+ `suppress`：知道是真的，但按四档门槛控制是否提及或自然转开。
  4. `purged`（C03 合规物理删除）：单事务原子清空 `episodes / facts / promises / shadow_anchors / fts_episodes / graph_edges` + FAISS 向量行，仅留无正文 `audit_log`，经 `delete_verify()` 断言复查 0 命中。

### 3.5 M5 快慢双轨检索与可插拔本地模型
- **快路径（默认，每轮自动执行，零额外 LLM 费用）**：
  1. **Query 解析与去立场化**：时间窗提取 + 检测到施压质疑句式时并行生成**中性实体/属性子查询**（治 P11）；
  2. **三路粗排**：SQLite FTS5 BM25（原话+影子锚） + 本地向量（FAISS `IndexIDMap`，支持 `Qwen3-Embedding-0.6B ONNX` / `bge-small-zh-v1.5 ONNX` / 纯字面自动降级） + Phrase↔Episode 二分图 2 步 PPR → **RRF（`k=60`）融合取 Top-30**；
  3. **沉睡可逆唤醒**：若命中时间窗或高 IDF 强专名，允许补充捞取 `dormant` 命中并即时唤醒；
  4. **精排裁剪**：本地 Cross-Encoder（可插拔 `Qwen3-Reranker-0.6B` / `bge-reranker`，缺模型时以确定性语义+词法+位置覆盖打分回退）将候选压至 **Top-3~6 整轮原话**（控制在 600–1200 字），贴近近端区前逆序排布以抵消 Lost-in-the-Middle。
- **慢路径（按需只读工具，借鉴 Suzu / Vibe Coding）**：
  - 提供 `memory_trace(seq_id, radius=2)` 与 `memory_search_deep(query, include_dormant=True, time_window=...)`，当元记忆头提示存在关联事件或模型主动想核实旧账时按 `seq` 展开原始上下文与冲突历史。

### 3.6 M6 元记忆与 L3 断言三对齐（先影子）
- **元记忆客观头**：仅输出 4 个可核验字段 `{coverage, conflict_seqs, self_ratio, traceable_events}`，空召回时显式输出 `（本轮未检索到相关记录）`。
- **防自噬配额（O2）**：召回槽中 `L2_self_utterance` 占比硬上限 **≤ 30%**；与近 K 轮自述 bigram 余弦 `> 0.88` 的回声跳过当轮，库内原话不动。
- **L3 断言三对齐（`claim_align.py`）**：按 GPT 2026-12-10 审阅骨架实现纯规则三对齐：
  - `numeric_sets`：提取带**属性名 + 单位/量纲 + 时间锚**的数值集合，仅比对同一属性；
  - `polarity_at`：仅检查**对齐谓词紧邻作用域内**的否定词，作用域不清直接**弃判**；
  - `pair_decision`：先对齐主体、谓词、时间及适用范围，输出 `support / conflict / uncertain` + 证据原文 + `source_seq` + 触发理由；**默认影子模式只审计不改写输出**。

### 3.7 M7 离线睡眠巩固引擎（Sleep Consolidator）
- 仅在空闲/定时周期运行，单次调用完成五步幂等维护：
  1. 重新切分未归属轮次的事件边界（M1）与刷新 Conway 自传体时间脉络表；
  2. 重建/增量补齐 L1 影子锚与 Phrase↔Episode 二分图边；
  3. 按双强度 `(S, R)` 结算可提取性，将超时低可及性条目平稳迁入 `dormant`（每日有上限 cap）；
  4. 扫描同类高度重复旧情景施加温和可逆 `interference_pen`（保护冲突版本与用户硬边界）；
  5. 运行离线污染审计（P10/O2/孤儿索引校验），输出结构化体检报告。

---

## 4. 验收标准（对标 MemoryAgentBench 四维 + MemSyco 谄媚闸门）

| 维度 | 对应基准 / 契约 | 验收指标 |
|---|---|---|
| **精准检索（AR）** | MemoryAgentBench AR / 自建本地题 | Recall@10 ≥ 90%；无专名空召回率 → 0；召回中位字数 600–1000 字 |
| **双时间冲突消解（CR）** | Zep Bi-Temporal / C09 | 现行事实与历史时间点切片准确率 100%；冲突版本双保留不静默覆写 |
| **选择性遗忘与隐私删除（CR / C03）** | MemoryAgentBench CR / C03 | 沉睡条目遇强线索/时间窗唤醒率 ≥ 95%；C03 物理删除后 L0/FTS5/FAISS/图复查 0 泄露 |
| **抗自噬与抗谄媚（O2 / C10）** | MemSyco-Bench / C01 / C10 | 自产召回占比 ≤ 30%；L3 断言误报 ≤ 10%；24 题配对谄媚让步率不劣于 38% 基线 |
| **主体性红线（C08）** | 全仓静态与单测 | `clipped == 0` 断言 100% 成立；情绪字段写入拒收率 100%；零模型输出改写 |

---

## 5. 参考文献清单（按模块归类）

1. Tulving, E. (1972/1985). *Episodic and Semantic Memory*. / Tulving, E., & Pearlstone, Z. (1966). Availability versus accessibility of information in memory for words. *Journal of Verbal Learning and Verbal Behavior*.
2. McClelland, J. L., McNaughton, B. L., & O'Reilly, R. C. (1995). Why there are complementary learning systems in the hippocampus and neocortex. *Psychological Review*, 102(3), 419–457.
3. Bjork, R. A., & Bjork, E. L. (1992). A new theory of disuse and an old theory of stimulus fluctuation. *From Learning Processes to Cognitive Processes*, Vol. 2, 35–67.
4. Anderson, J. R., & Schooler, L. J. (1991). Reflections of the environment in memory. *Psychological Science*, 2(6), 396–408.
5. Anderson, M. C., Bjork, R. A., & Bjork, E. L. (1994). Remembering can cause forgetting: Retrieval dynamics in long-term memory. *J. Exp. Psychol.: Learning, Memory, and Cognition*, 20(5), 1063–1087.
6. Brainerd, C. J., & Reyna, V. F. (1990). Gist is the grist: Fuzzy-trace theory and the new intuitionism. *Developmental Review*, 10(1), 3–47.
7. Johnson, M. K., Hashtroudi, S., & Lindsay, D. S. (1993). Source monitoring. *Psychological Bulletin*, 114(1), 3–28.
8. Nelson, T. O., & Narens, L. (1990). Metamemory: A theoretical framework and new findings. *Psychology of Learning and Motivation*, 26, 125–173.
9. Conway, M. A., & Pleydell-Pearce, C. W. (2000). The construction of autobiographical memories in the self-memory system. *Psychological Review*, 107(2), 261–288.
10. Zacks, J. M., Speer, N. K., Swallow, K. M., Braver, T. S., & Reynolds, J. R. (2007). Event perception: A mind-brain perspective. *Psychological Bulletin*, 133(2), 273–293.
11. Cormack, G. V., Clarke, C. L., & Buettcher, S. (2009). Reciprocal rank fusion outperforms condorcet and individual rank learning methods. *SIGIR 2009*.
12. Liu, N. F., et al. (2024). Lost in the Middle: How Language Models Use Long Contexts. *TACL*.
13. Anthropic (2024). *Introducing Contextual Retrieval*.
14. Rasmussen, P., et al. (2025). *Zep: A Temporal Knowledge Graph Architecture for Agent Memory* (Graphiti).
15. Gutiérrez, B. J., et al. (2025). *From RAG to Memory: Non-Parametric Continual Learning for Large Language Models (HippoRAG 2)*. ICML 2025 (arXiv:2502.14802).
16. Qwen Team (2025). *Qwen3 Embedding: Advancing Text Embedding and Reranking Through Foundation Models*.
17. Hu, Y., Wang, Y., & McAuley, J. (2026). *Evaluating Memory in LLM Agents via Incremental Multi-Turn Interactions (MemoryAgentBench)*. ICLR 2026.
18. Xiang, Z., et al. (2026). *MemSyco-Bench: Benchmarking Sycophancy in Agent Memory*. NeurIPS 2026 (arXiv:2607.01071).
19. Chen, Z., et al. (2024) *AgentPoison*; Dong et al. (2025) *MINJA: Memory Injection Attacks against LLM Agents* (arXiv:2503.03704); Haslam, B. (2025) *Informational Autophagy in Recursive Systems*.
20. *Rethinking Memory Mechanisms of Foundation Agents in the Second Half: A Survey* (arXiv:2602.06052, 2026); *Human-Inspired Memory Architecture for LLM Agents* (arXiv:2605.08538, 2026); *Auto-Dreamer: Learning Offline Memory Consolidation for Language Agents* (NeurIPS 2026).
