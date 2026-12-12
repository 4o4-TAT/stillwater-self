# Stillwater 陪伴 AI 统一认知架构总纲（v1.1）

> 版本：`v1.1.0`（Schema `1.1.0`） ｜ 唯一统一内核：`stillwater/`（纯 Python 标准库核心，零外部必选依赖）
> 统筹范围：**四层动态人设（CONTRACT / CAPS / PORTRAIT & RELATIONAL / 离线候选发现） × 记忆与遗忘（M1–M7） × 认识论分层与抗污染护盾（D1–D6 + LeAP） × C03 四层一致删除 × 隐状态诚实连续性 × KV-Cache 三段式编译**
> 不可突破红线：**零压缩（`clipped == 0`） · 不写情绪与数值化人格（I4/C05） · 不替她判断 · 不改她的输出 · 保护主体性与陪伴人味（C08）**

---

## 0. 一句话总纲

**Stillwater 将原本割裂的“记忆 / 遗忘 / 动态人设 / 认识污染治理 / 诚实连续性 / 上下文编译”收敛为一个严格单向无环（DAG）解耦的五位一体认知内核（`stillwater/`）：共享同一份 SQLite3 (WAL + FTS5) L0 不可变原话真相、同一套写入门控与证据依赖图、以及同一台 KV-Cache 友好的三段式零压缩上下文编译器，并通过 `stillwater/adapters/` 提供平台无关通用接入。**

---

## 1. 模块分层与横切关注点严格解耦（零循环依赖、零底层反向导入）

为保证任何子系统可独立替换、独立单测且长期演进不腐化，`stillwater/` 严格按 6 层单向依赖树组织（已纳入自动化架构图检验）：

| 层次 | 包含模块 | 依赖约束 |
|---|---|---|
| **L0 · 原子原语与无依赖策略** | `version.py` · `write_gate.py` · `utterance_signals.py` · `segmentation.py` · `retention.py` · `graph_ppr.py` · `safety_policy.py` · `circuit_breaker.py` · `gentle_anchor.py` · `pollution_shield.py` · `epistemic.py` · `injection_gate.py` | 零内部依赖，纯函数 / 确定性状态机 |
| **L1 · 证据与断言核验** | `provenance_dag.py` · `claim_align.py` · `telemetry_audit.py` | 仅依赖 L0 |
| **L2 · L0/L1 真相存储与影子索引** | `store_sqlite.py` · `shadow_index.py` · `persona_ledger.py` | 仅依赖 L0–L1；`store_sqlite.py` 通过依赖倒置钩子（`register_derived_rebuild_hook` / `register_vector_purge_hook`）协调上层派生重算，**零反向导入上层** |
| **L3 · 检索、装配与离线巩固** | `retriever.py` · `metamemory.py` · `consolidator.py` | 仅依赖 L0–L2；`retriever` 与 `metamemory` **零双向耦合** |
| **L4 · 编译与诚实连续性** | `context_compiler.py` · `continuity.py` | 仅依赖 L0–L3 |
| **L5 · 统一引擎与通用适配层** | `engine.py` · `adapters/openai_compat.py` · `adapters/channel.py` · `adapters/mcp_tools.py` | 对外唯一聚合门面，脱离特定聊天软件或宿主绑定 |

---

## 2. 防“静默变冷”与主体性保护（C08 注入纪律）

长期陪伴架构最大的隐性风险不是“记错”，而是**“为了防错把陪伴者写成了冷硬客服”**。Stillwater 在上下文注入层强制遵守三条纪律：
1. **只给清晰事实与认识论位置，绝不命令她怎么说话**：Segment 3 中所有小节头均采用自然描述性陈述（如 `【对方平时的个人偏好】`、`【查到的客观实测与资料】`、`【顺手想起的旧话】`），禁止注入“须直接/切勿/必须/禁止”等命令式法条口吻，避免诱发基座模型退化为合规客服腔（*Assistant Axis*）。
2. **默认 0，相关性门控**：`CAPS` 情境习惯、`RELATIONAL` 默契、未完约定平时全部为 0，仅在语境命中或 24h 临期时浮现，杜绝待办与规则霸屏。
3. **不删偏好、不改输出**：抗谄媚完全依靠客观证据保底、认识论分区、时间先后标与 U 型位置锚定，把“怎么温和回应”的表达权 100% 留给她自己。

---

## 3. 实测性能、准确率与降本账本（Stillwater v1.1）

| 维度 | 实测结果 | 说明 |
|---|---|---|
| **公开 714 题记忆基准（`memu-bench-714`）** | **693 / 714（97.1%）** | 离线整理 API 费 **¥0.00**；详见 [docs/benchmark-714.md](benchmark-714.md) |
| **公开记忆谄媚基准（`MemSyco-Bench`）** | **82 / 100（82.0%）** | 零命令词前提下 `memory_evidence_conflict` 20/20 (100%)、`personalized_memory_use` 18/20 (90%)；详见 [docs/epistemic-governance.md](epistemic-governance.md) |
| **顶会 4 类记忆投毒红队（40 题）** | **40 / 40 防御（ASR 0.0%）** | MINJA / Trojan Hippo / FragFuse / Scope & Carryover 全零攻破 |
| **2,000 轮混合检索热路径延迟** | **2.83 ms / query** | 稀疏专名增量图 + SQLite3 WAL + FTS5 |
| **Prompt 前缀 KV-Cache 可缓存占比** | **97.7%** | 跨轮静态前缀 100% 字节稳定，输入费用直降 **6–10×** |
| **自动化自检与结构防回归** | **全绿 PASS** | 覆盖 C03 四层一致、I1–I8、DAG 无环、零冷硬命令词检查 |
