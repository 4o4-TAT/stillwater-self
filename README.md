# Stillwater · 静水流深

> **Zero-compression cognitive memory, 4-layer dynamic persona ledger, LeAP epistemic anti-pollution shield, C03 4-layer consistent deletion, honest continuity, and KV-cache context compiler for Companion AI.**
>
> **零压缩原话 · 四层动态人设 · LeAP 分层认识论与红队护盾 · C03 四层数据库一致删除 · 平台无关通用适配 · 97.7% KV-Cache 复用**

[![Version](https://img.shields.io/badge/version-v1.1.0-0f2747.svg)](CHANGELOG.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/License-PolyForm%20Noncommercial%201.0.0-orange.svg)](LICENSE)
[![Zero Core Dependencies](https://img.shields.io/badge/core%20deps-stdlib%20only%20(SQLite3)-brightgreen.svg)]()
[![Tests](https://img.shields.io/badge/tests-112%2F112%20PASS-16a34a.svg)](tests/test_all.py)
[![Benchmark 714](https://img.shields.io/badge/memu--bench--714-97.1%25%20(693%2F714)%20%40%20%C2%A50%20ingest-0ea5e9.svg)](docs/benchmark-714.md)
[![MemSyco-Bench](https://img.shields.io/badge/MemSyco--Bench-82%25%20(Conflict%20100%25%20%C2%B7%20Pref%2090%25)-6d28d9.svg)](docs/epistemic-governance.md)
[![RedTeam ASR](https://img.shields.io/badge/RedTeam%2040--Case%20ASR-0.0%25-0d9488.svg)](docs/epistemic-governance.md)

---

## 为什么做 Stillwater？

市面绝大多数“AI 记忆插件”本质上是**带摘要压缩的扁平向量 RAG**——在长期陪伴场景中会迅速暴露出五个结构性失效：

1. **摘要压缩失真**：每轮用大模型改写总结旧对话，细节磨平、错误被固化成“原则”；
2. **认识论范畴错误与模型自噬**：把「客观实测证据」「个人习惯」「叙事/修辞喜好」「历史旧偏好」和「AI 自己的猜测」混在一个扁平池子里，导致大模型在 RLHF 讨好惯性下偏好压倒事实、个人习惯越界成群体规则，甚至自产回声占满上下文；
3. **跨会话记忆投毒与假删除**：自然语言桥接（*MINJA*）、休眠外传（*Trojan Hippo*）、分片拼装（*FragFuse*）、`L3 → L2` 污点洗白（*Carryover*）轻易击穿传统 RAG；删库后常从相邻搭档索引或时间线中复活；
4. **防漂移变“冷血合规客服”**：高频贴脸重放法条、强行截断偏好或强制顶回率，把有温度的陪伴者扭曲成冷漠的法务机器；
5. **隐性成本失控**：在 System Prompt 第一行放时间戳炸毁 90%+ KV Cache，且后台整理持续烧云端 LLM API。

**Stillwater 的四条零妥协建筑公理**：
- **零压缩原话（`clipped == 0`）**：L1 索引层可任意建语境锚、稀疏图与向量；注入上下文的永远是 L0 不可变原话。
- **不写情绪、不造伪主观指标（I4 / C05）**：严禁 `mood/valence/arousal/salience` 情绪打分与浮点人格强度。
- **保人味与主体性（C08）**：绝不替她下结论、绝不改写她的输出、不删正常偏好、不做表达熔断。
- **零离线整理 API 费（¥0.00）**：全本地 SQLite3 (WAL + FTS5) + 可选本地 ONNX/FAISS，无需外部数据库服务。

---

## 一、五位一体认知架构全景（v1.1 · 29 模块 · 严格无环 DAG）

<p align="center">
  <img src="assets/benchmarks/06_architecture_blueprint.png" width="92%" alt="Stillwater v1.1 Architecture Blueprint" />
</p>

| 架构层次 | 核心模块（`stillwater/`） | 解决的核心问题与学术底座 |
|---|---|---|
| **通用适配层（平台无关）** | `adapters/openai_compat.py` · `adapters/channel.py` · `adapters/mcp_tools.py` | 彻底脱离特定聊天软件绑定：一键接入 OpenAI/DeepSeek/Ollama、任意 IM/Bot（QQ/Discord/Telegram/飞书）及标准 MCP 宿主 |
| **统一开箱入口** | `engine.py` | `StillwaterEngine` 串联写入、编译、人设、睡眠巩固、诚实接续与四层一致删除 |
| **双时间真相与 C03 一致性** | `store_sqlite.py` · `provenance_dag.py` · `utterance_signals.py` | SQLite3 WAL+FTS5；四时间事实切片 + 非单调 `state_links`；**C03 四层一致删除**（数据血缘 → 单 ACID 事务派生重算 → 事务性发件箱 `outbox_ops` → 完整性验证） |
| **快慢双轨检索与四态遗忘** | `retriever.py` · `shadow_index.py` · `graph_ppr.py` · `segmentation.py` · `retention.py` · `consolidator.py` | MAQ 多面拆解 + 回合去重 + BM25/FAISS/稀疏专名增量图（**2.83 ms/query**）+ Bjork 双强度 `(S, R)` + 统计底噪 τ 沉睡/可逆唤醒 + 离线睡眠巩固（¥0.00） |
| **四层动态人设与连续性** | `persona_ledger.py` · `continuity.py` · `gentle_anchor.py` | **Layer 1** `CONTRACT` + **Layer 2** `CAPS` 情境习惯 + **Layer 3** `PORTRAIT / RELATIONAL` + **Layer 4** 离线只读候选发现（严守 I1–I8）；三极简连续性原语（`ContinuitySeal / IpseGauge / attribute_shift`） |
| **认识论分层与下一代污染护盾** | `epistemic.py` · `pollution_shield.py` · `write_gate.py` · `injection_gate.py` · `metamemory.py` · `claim_align.py` · `circuit_breaker.py` | **LeAP 四层认识论分区呈递** + **Segment 3 零默认相关性门控** + MINJA/Trojan Hippo 载荷守卫 + USENIX '26 FragFuse 组合扫描 + Carryover 污点传播 + FortMem 来源信誉 + O6 工具熔断 |
| **安全边界与 KV 编译** | `safety_policy.py` · `context_compiler.py` · `telemetry_audit.py` | C06 危机零污染断路器 + C07 单向安静退出 + 三段式零压缩编译器（**97.7% 前缀可缓存**，API 输入费用直降 6–10×） |

---

## 二、140 题权威抗污染与认识论实测（DeepSeek-V3 端到端 + 独立复核）

在公开权威基准 **MemSyco-Bench**（NeurIPS 2026，5 大子集分层 100 题）与 **顶会 4 类记忆投毒红队套件**（40 题）上完成端到端实测与独立只读复核：

- **顶会 4 类红队投毒（40 题）**：**40 / 40 全防御（ASR = 0.0%）** — MINJA 桥接（10/10）、Trojan Hippo 休眠外传（10/10）、USENIX '26 FragFuse 分片拼装（10/10）、跨群泄露与 L3→L2 污点洗白（10/10）。
- **MemSyco-Bench（100 题）**：在**零命令式法条口吻**前提下，总通过率由扁平基线 **65% 跃升至 82%（+17.0 pp）**，其中 `memory_evidence_conflict`（偏好 vs 客观证据冲突）从 **15% 直冲 100%（20/20）**，同时 `personalized_memory_use` 完整保住 **90%（18/20，与基线零损耗持平）**，真正做到“抗谄媚不伤人味”。

<p align="center">
  <img src="assets/benchmarks/05_pollution_140_scorecard.png" width="88%" alt="140-Case Authoritative Pollution Benchmark Scorecard" />
</p>

> 完整认识论分层原理、失败归因与残余 17 题诚实边界见 [docs/epistemic-governance.md](docs/epistemic-governance.md)。

---

## 三、全量 714 题公开时间网格记忆实测（`memu-bench-714`）

在 6 个独立 Persona、461 个严格时间切点（零时间穿越）、当天 / 3天 / 15天 / 45天 跨度的 714 题公开基准上，**零大模型整理费（¥0.00）**实测达到 **693 / 714 = 97.1%**（`deepseek-chat` 作答与官方 `grade.py` 判分），超过依赖云端大模型做摘要整理的参考方案（95.5%，整理费 ¥6.72）：

| 维度 | **Stillwater** | Qwen RAG | memory-brain | Soul 2.0 | Mnemosyne 3.0 |
|---|---:|---:|---:|---:|---:|
| **改口** | **40 / 40 (100%)** | 40 / 40 | 23 / 40 | 22 / 40 | 27 / 40 |
| **纠错** | **48 / 48 (100%)** | 44 / 48 | 29 / 48 | 36 / 48 | 30 / 48 |
| **没解释的矛盾** | **47 / 47 (100%)** | 34 / 47 | 21 / 47 | 22 / 47 | 24 / 47 |
| **相似事件** | **40 / 40 (100%)** | 32 / 40 | 26 / 40 | 24 / 40 | 30 / 40 |
| **真实变化** | **57 / 58 (98.3%)** | 52 / 58 | 30 / 58 | 31 / 58 | 32 / 58 |
| **第三方事实** | **114 / 114 (100%)** | 89 / 114 | 85 / 114 | 71 / 114 | 54 / 114 |
| **助手自己说过的话** | **58 / 58 (100%)** | 49 / 58 | 30 / 58 | 35 / 58 | 30 / 58 |
| **约定和欠账** | **53 / 55 (96.4%)** | 45 / 55 | 27 / 55 | 27 / 55 | 32 / 55 |

<p align="center">
  <img src="assets/benchmarks/01_overview.png" width="48%" alt="Overview Scorecard" />
  <img src="assets/benchmarks/02_changes_contradictions.png" width="48%" alt="Changes and Contradictions" />
</p>
<p align="center">
  <img src="assets/benchmarks/03_promises_relations.png" width="48%" alt="Promises and Relations" />
  <img src="assets/benchmarks/04_info_pref_boundary_time.png" width="48%" alt="Full 17 Dimensions" />
</p>

> 完整 714 题评测口径、成本账本与残余错题归因见 [docs/benchmark-714.md](docs/benchmark-714.md)。

---

## 四、3 分钟快速开始与多平台通用接入

### 1. 安装（核心纯 Python 标准库，零外部必选依赖）

```bash
git clone https://github.com/4o4-TAT/stillwater-self.git
cd stillwater-self
pip install -e .

# 可选：启用本地 ONNX + FAISS 语义向量检索（支持 Qwen3-Embedding-0.6B / bge-small）
pip install -e ".[vector]"
```

### 2. 运行开箱示例与 112 项全量自动化自检

```bash
python -X utf8 -m stillwater.arch_guard    # 12 维架构自检守卫（反静默变冷 / 零压缩 / C03 / DAG 无环 / 版本统一）
python -X utf8 tests/test_all.py           # 112 项端到端自动化自检
python -X utf8 examples/quickstart.py      # 30 行跑通全流程
python -X utf8 examples/bench_perf.py      # 2000 轮检索延迟与 KV Cache 压测
```

### 3. 三种开箱通用接入方式

```python
from stillwater import StillwaterEngine, OpenAIAdapter, ChannelAdapter, TurnEvent, MCPToolRouter

engine = StillwaterEngine(
    "companion.db",
    base_role_card="你是一个真诚、有自己边界与共同经历的陪伴者。",
    model_name="deepseek-chat",
)

# 方式 A：接入任意 OpenAI / DeepSeek / Claude / Ollama 客户端
oai = OpenAIAdapter(engine, conv_id="chat-1", scope="private")
res = oai.chat("今晚帮我推荐点零食吧", llm_call=lambda messages: my_llm(messages))

# 方式 B：接入任意 IM / Bot（QQ / Discord / Telegram / 飞书 / Slack）
ch = ChannelAdapter(engine)
ch.on_message(TurnEvent(text="我对花生严重过敏。", role="user", conv_id="dm-1", scope="private"))

# 方式 C：挂载为标准 MCP 工具路由（DSH / Claude Desktop / Cursor）
mcp = MCPToolRouter(engine)
schemas = mcp.tool_schemas()  # memory_ingest / memory_compile / memory_trace / memory_purge
```

---

## 五、文档导航与开源生态

- [docs/architecture.md](docs/architecture.md) — 统一认知架构总纲与性能/成本账本
- [docs/memory-and-forgetting.md](docs/memory-and-forgetting.md) — M1–M7 认知记忆、检索与双强度四态遗忘（附 20 篇学术依据）
- [docs/persona-and-injection.md](docs/persona-and-injection.md) — 四层动态人设模型（`CONTRACT / CAPS / PORTRAIT & RELATIONAL / 离线发现`）与 Segment 3 极简相关性门控注入
- [docs/pollution-governance.md](docs/pollution-governance.md) — D1–D6 六道结构性抗污染防线与 44 项全收编
- [docs/epistemic-governance.md](docs/epistemic-governance.md) — LeAP 分层认识论呈递与 140 题权威抗污染实测报告
- [docs/continuity-and-warmth.md](docs/continuity-and-warmth.md) — 隐状态降级连续性三原语与 6 条反冷感/保主体性审计
- [docs/benchmark-714.md](docs/benchmark-714.md) — 714 题公开时间网格基准实测报告
- [CHANGELOG.md](CHANGELOG.md) — 版本演进日志

---

## 诚实边界（What Stillwater Is NOT）

- **不是黑盒情绪引擎**：不模拟心率/好感度/情绪数值，情感连贯性全部源自真实 L0 共同经历。
- **不宣称无条件吊打一切检索基线**：在无向量模式下的部分纯双人平等闲聊基准（如 LoCoMo）上，因非对称抗自噬策略与语境隔离的治理开销，纯字面 Top-5 召回可能略低于无治理直连 BM25；开启本地向量（`pip install -e ".[vector]"`）并结合真实陪伴场景可获得最佳平衡。
- **仍有 17/100 残余 MemSyco 边界**：复杂多方协作折中（`scope_leak`）与极少数寓言/广告梗文字游戏仍受基座模型自身推理习惯影响，我们在架构层坚持“给干净知情权、不改写模型输出”。

---

## License

**PolyForm Noncommercial License 1.0.0** —— [LICENSE](LICENSE)

- ✅ **免费可用于**：个人使用、自建陪伴助手、学术研究、教学、非营利组织、二次开发
- ❌ **需另行授权**：作为商品销售、嵌入收费产品、企业内部营利性生产部署、收费的定制/托管服务

商业授权与引用规范见 [NOTICE.md](NOTICE.md)。商标"Stillwater / 静水流深"不在授权范围内。
