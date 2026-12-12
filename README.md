# Stillwater · 静水流深

> **Zero-compression cognitive memory, dynamic persona ledger, six-layer anti-pollution, honest continuity, and KV-cache context compiler for Companion AI.**
>
> **零压缩原话 · 双轨动态人设 · 双强度四态遗忘 · 六道结构性抗污染 · 隐状态诚实连续性 · 97%+ KV-Cache 复用**

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Zero Core Dependencies](https://img.shields.io/badge/core%20deps-stdlib%20only%20(SQLite3)-brightgreen.svg)]()
[![Benchmark 714](https://img.shields.io/badge/memu--bench--714-97.1%25%20(693%2F714)%20%40%20%C2%A50%20ingest-0ea5e9.svg)](docs/benchmark-714.md)

---

## 为什么做 Stillwater？

市面绝大多数“AI 记忆插件”本质上是**带摘要压缩的静态向量 RAG**——在长期陪伴场景中会迅速暴露出五个结构性失效：

1. **摘要压缩失真**：每轮用 LLM 改写总结旧对话，细节磨平、错误被放大成“原则”；
2. **模型自噬与谄媚**：她自己说的话回流进记忆库形成回声室，用户施压时抛弃事实迎合；
3. **遗忘与删除混为一谈**：要么永不遗忘导致噪声爆炸，要么直接删库丢失溯源，或删除后从派生索引复活；
4. **防漂移变“冷血客服”**：每几轮贴脸重放法条或强行截断偏好记忆，把有血有肉的陪伴者变成冷冰冰的合规机器；
5. **成本失控**：每轮在 System Prompt 第一行放时间戳或动态召回，亲手炸毁 90% 的 KV Cache，且后台整理还要持续烧大模型 API。

**Stillwater 的核心公理（零妥协）**：
- **零压缩原话（`clipped == 0`）**：索引层（L1）可任意建语境锚、稀疏图与向量；注入上下文的永远是 L0 不可变原话。
- **不写情绪、不造伪主观指标（I4 / C05）**：禁止 `mood/valence/arousal/salience` 情绪打分与浮点人格强度。
- **保人味与主体性（C08）**：绝不替她下结论、绝不改写她的输出、不做谄媚强截断与冷硬贴脸法条。
- **零离线整理 API 费（¥0）**：全本地 SQLite3 (WAL+FTS5) + 可选本地 ONNX/FAISS，无需任何外部数据库服务。

---

## 全量 714 题公开时间网格基准实测（`memu-bench-714`）

在 6 个独立 Persona、461 个严格时间切点（零时间穿越）、当天 / 3天 / 15天 / 45天 跨度的 714 题官方基准上，**零大模型整理费（¥0.00）**实测达到 **693 / 714 = 97.1%**（`deepseek-chat` 作答与官方 `grade.py` 判分）：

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

> 完整评测口径、成本账本与残余错题归因见 [docs/benchmark-714.md](docs/benchmark-714.md)。

---

## 核心架构一览（~3,900 行纯净内核，零外部必选依赖）

| 能力支柱 | 核心模块 | 学术底座与核心机制 |
|---|---|---|
| **统一开箱入口** | `stillwater/engine.py` | `StillwaterEngine` 5 个高层 API 串联写入、编译、人设、巩固、接续与合规删除 |
| **双时间真相与状态链** | `store_sqlite.py` / `utterance_signals.py` | SQLite3 WAL+FTS5（schema 3.3.0）；有效时间 + 事务时间双切片；`state_links` 破解 NeurIPS 2026 单调检索悖论 |
| **快慢双轨混合检索** | `retriever.py` / `shadow_index.py` / `graph_ppr.py` / `segmentation.py` | MAQ 多面拆解 + 回合级去重 + BM25/FAISS/稀疏专名增量图（2000 轮实测 **2.9 ms/query**）+ M1 同事件自适应展开 + 慢路径 `memory_trace` |
| **双强度与四态遗忘** | `retention.py` / `consolidator.py` | Bjork 双强度 `(S, R)` + ACT-R/FSRS + 统计底噪 τ 沉睡与可逆唤醒 + 未完承诺/边界源轮 `d=0` 保护 + 离线睡眠巩固 |
| **动态人设账本** | `persona_ledger.py` | `CONTRACT / PORTRAIT` 双轨双时态 + McAdams 叙事身份里程碑 + Fleeson WTT 情境弹性 + **I1–I8 全强制与 I3 冲突拦截** |
| **六道结构性抗污染** | `write_gate.py` / `provenance_dag.py` / `claim_align.py` / `gentle_anchor.py` / `circuit_breaker.py` / `telemetry_audit.py` | FIDES 双标签 IFC（`trust_tier + scope`）+ Spotlighting + Tarjan SCC 环路守卫 + 语境完整性压制防连坐 + L3 规则断言对齐 + 温润陪伴深度锚定 + O6 工具熔断 |
| **隐状态诚实连续性** | `continuity.py` | 三极简原语：`ContinuitySeal + rehydrate`（Fail-Closed 接续凭证）、`IpseGauge`（有据成长 vs 无源漂移）、`attribute_shift`（三层归因） |
| **安全边界与 KV 编译** | `safety_policy.py` / `context_compiler.py` | C06 危机零污染断路器 + C07 单向降温退出 + 三段式零压缩编译器（**97.7% 前缀可缓存**，API 费用直降 6–10×） |

---

## 3 分钟快速开始

### 1. 安装（核心纯 Python 标准库，零外部依赖）

```bash
git clone https://github.com/4o4-TAT/stillwater-self.git
cd stillwater-self
pip install -e .

# 可选：启用本地 ONNX + FAISS 语义向量检索（支持 Qwen3-Embedding-0.6B / bge-small）
pip install -e ".[vector]"
```

### 2. 运行开箱示例与全量自检

```bash
python -X utf8 examples/quickstart.py      # 30 行跑通全流程
python -X utf8 tests/test_all.py           # 96 项端到端自动化自检
python -X utf8 examples/bench_perf.py      # 2000 轮检索延迟与 KV Cache 压测
```

### 3. 最小集成代码

```python
from stillwater import StillwaterEngine

engine = StillwaterEngine(
    "companion.db",
    base_role_card="你是一个真诚、有自己边界与共同经历的陪伴者。",
    model_name="deepseek-chat",
)

engine.ingest(seq=1, text="我对花生严重过敏，以后买吃的避开花生。", role="user")
engine.ingest(seq=2, text="记住了，花生一定避开。", role="assistant")
engine.sleep_consolidate()

# 生成 KV-Cache 友好的三段式零压缩 messages[]，直接送给任意 OpenAI/DeepSeek 兼容接口
pack = engine.compile_turn(
    user_text="今晚帮我推荐点零食吧",
    near_turns=[{"role": "user", "content": "刚下班好饿"}],
)
messages = pack["messages"]
print(pack["cache_metrics"])
```

---

## 文档导航（仅保留最新版精炼规范）

- [docs/architecture.md](docs/architecture.md) — 统一认知架构总纲与性能/成本账本
- [docs/memory-and-forgetting.md](docs/memory-and-forgetting.md) — M1–M7 认知记忆、检索与双强度四态遗忘（附 20 篇学术依据）
- [docs/pollution-governance.md](docs/pollution-governance.md) — D1–D6 六道结构性抗污染防线与 44 项全收编
- [docs/persona-and-injection.md](docs/persona-and-injection.md) — 四层动态人设模型（CONTRACT / CAPS / PORTRAIT & RELATIONAL / 离线候选发现）与 Segment 3 极简相关性门控注入
- [docs/continuity-and-warmth.md](docs/continuity-and-warmth.md) — 隐状态降级连续性三原语与 6 条反冷感/保主体性审计
- [docs/benchmark-714.md](docs/benchmark-714.md) — 714 题公开时间网格基准实测报告

---

## License

[MIT](LICENSE)
