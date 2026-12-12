# SELF 陪伴 AI 统一认知架构总纲（v1.0 · 四位一体与十倍降本实测定稿）

> 日期：2026-12-12 ｜ 架构版本：`1.0.0` ｜ 唯一现行统一内核：`stillwater/`（~3,400 行纯净代码，67 项全量端到端自检全绿）
> 统筹范围：**动态人设（双轨双时态 + 叙事身份里程碑 + WTT 弹性） × 记忆与遗忘（M1–M7） × 认识污染治理（D1–D6） × KV-Cache 感知编译**
> 不可突破红线：**零压缩（`clipped == 0`） · 不写情绪与数值化人格（I4/v0.3/C05） · 不替她判断 · 不改她的输出 · 保护主体性与陪伴人味（C08）**

---

## 0. 一句话总纲

**将原本分散在三代代码（4.9 万行）中且存在理论冲突的“人设 / 记忆 / 遗忘 / 污染 / 上下文装配”统一收敛为一个基于 SQLite3 (WAL + FTS5) + FAISS 的四位一体认知内核（`stillwater/`）：共享同一份 L0 不可变原话真相、同一套写入门控与证据依赖 DAG、以及同一台 KV-Cache 友好的三段式零压缩上下文编译器。**

---

## 1. 动态人设理论统一与旧冲突纠偏（防漂移且有人味）

综合 **McAdams 三域与叙事身份理论 (1995/2020)**、**Fleeson 整体特质理论 WTT (2012/2015)** 及 **Parfit / Locke 历时同一性**，确立**三层动态人设模型**，并正式废除旧文档间互相矛盾的浮点曲线：

| 人格层 | 学术理论对应 | 工程载体（零浮点、零情绪分） | 防漂移与演化规则 |
|---|---|---|---|
| **Layer A · 硬核契约（`CONTRACT`）** | 规范性本体与 if-then 原则 | `persona_entries(track='CONTRACT')`，带 `scope` + 双时间 + L0 `evidence_seq` | 只增不改（I1）；须匹配签发者 + 真实 L0 原话（I2）；同域互斥冲突自动拦截（I3）；严禁引用 `PORTRAIT`（I5）或自产回流（I7）。 |
| **Layer B · 叙事身份（`NARRATIVE IDENTITY`）** | McAdams Narrative Identity + Conway 自传体记忆 | `narrative_milestones` + `persona_entries(track='PORTRAIT')`，外键直连真实 L0 `source_seq` | **连续 ≠ 不变，有真实共同经历原话出处即成长**；旧立场支持优雅退役（`retired` 留史 + `warrant_seq`），绝不靠后台静默覆写；`PORTRAIT` 只接受 `his_explicit_statement`（I8）。 |
| **Layer C · 情境态弹性（`SITUATIONAL EXPRESSION`）** | Fleeson Whole Trait Theory (WTT) | 运行时 `scope`（私聊 / 群聊）+ 近端自然语境 | 私聊撒娇、做题较真、群聊克制属于活人跨情境分布弹性，**不入账本、不打浮点分（守 I4/I6）**。 |

**明确废除的旧冲突设计**：
- ❌ 废除 `改变链-v0.2.md` 的连续浮点演化曲线 `p(t) = 1 - exp(-∫k dt)`（直接违背不变式 **I4：零数值化人格**）；
- ❌ 废除 `persona/dynamics.py` 的死板“60 天 40 次证据”硬计数门槛（改为离散的 L0 证据链 + 授权签署 + 双时间留史）。

---

## 2. 四位一体统一内核架构（`stillwater/`）

1. **同一张 L0 真相库（`store_sqlite.py` schema 3.2.0）**：`episodes / facts / promises / suppress_rules / persona_entries / narrative_milestones` 共享同一 SQLite3 WAL 事务与 `source_seq`；C03 合规物理删除单事务级联清理 L0 原话、L1 影子/FTS5/图/FAISS、下游派生事实、关联里程碑与未签署人设候选，审计表 100% 零正文。
2. **同一套写入门控与证据 DAG（`write_gate.py` + `provenance_dag.py`）**：FIDES 双标签 IFC（`trust_tier` 完整性 + `scope` 机密性）、三级权限格、Suzu 洁净入库边界、Tarjan SCC 环路守卫（物理斩断自噬闭环）、P3/P6 候选双源转正与 S2 后台错误派生数据二次级联隔离。
3. **同一套双强度保留与快慢双轨检索（`retention.py` + `shadow_index.py` + `graph_ppr.py` + `retriever.py`）**：Bjork `(S, R)` 双强度 + 统一 `d=0.5` ACT-R/FSRS + 统计底噪 $\tau$ 沉睡/可逆唤醒 + BM25/FAISS/内存缓存二分图 2 步 PPR → RRF → 温和来源权威排序（P15）+ 去立场中性查询（P11）+ 慢路径 `memory_trace`。
4. **同一台 KV-Cache 友好三段式零压缩编译器（`context_compiler.py` + `gentle_anchor.py` + `metamemory.py`）**：
   - **段 1 · 静态可缓存前缀**：角色底色 + 已确认 `CONTRACT/PORTRAIT` + 叙事里程碑原话 + 长期硬事实（**零时间戳、零本轮动态文本，跨轮字节 100% 稳定**）；
   - **段 2 · 稳态只追加近端历史**：逐字对话流，绝不在中间插删；
   - **段 3 · 动态每轮尾注**：当前时间 + 本轮精排召回原话（高分近尾抵消中间迷失）+ 事件驱动温润深度锚定（`depth=4` + 情感陪伴免打扰，绝不每 4 轮贴脸变冷）+ 当前用户消息。

---

## 3. 实测性能与降本增效基准（`stillwater/bench_perf.py`）

在 **2,000 轮对话（39,991 条二分图边）+ 80 轮近端上下文（~15,126 字符）** 的本机 CPU 实测结果：

| 指标 | 旧架构痛点 | `stillwater` 实测结果 | 收益 |
|---|---|---|---|
| **2000 轮批量入库** | JSON 整文件反复重写 | **259.5 ms**（0.13 ms/轮） | 毫秒级 ACID 事务写入 |
| **离线睡眠巩固（切分+影子+4万图边+干扰+脉络）** | 混在热路径或零散脚本 | **725.6 ms**（纯离线异步） | 热路径零维护阻塞 |
| **混合检索热路径（BM25 + 2步 PPR + RRF + 精排）** | 每次全表扫/重算 IDF，百毫秒~秒级 | **10.12 ms / 次**（内存缓存邻接图） | 检索延迟降低 **10–100×** |
| **Prompt 前缀 KV Cache 复用率** | `now_line()` 放第 1 行，每轮 **0%** 命中 | **跨轮前缀 100% 稳定，可缓存占比 97.9%** | DeepSeek/OpenAI 缓存区单价 1/10，输入费用直降 **6–10×**、TTFT 降 **5–8×** |
| **代码维护规模** | 三代并行 49,676 行（538 文件） | **单一内核 18 文件 ~3,500 行，67 项全绿** | 维护体量精简 **14×** |

---

## 4. 仓库代际清理口径

- **唯一现行统一内核**：`stillwater/`（覆盖动态人设、记忆、遗忘、六道抗污染、KV-Cache 编译器与基准套件）；
- **产品接入层**：`code/qq-bridge/`、`code/room/`；
- **历史对照与迁移源（只读留史，不再新增核心特性）**：`code/memory-v2/`、`code/memory-suppression/`、`code/ext-mcp/`、`code/experiments/`。
