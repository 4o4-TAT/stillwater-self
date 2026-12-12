# SELF 认识污染治理架构定稿（v2 · 六道结构性防线与陪伴友好原则）

> 日期：2026-12-12 ｜ 对应横切关注点：`concern-provenance` / `concern-boundaries` / `concern-privacy` / `concern-evidence` / `concern-modality`
> 对应契约：C01、C03、C05、C06、C07、C08、C09、C10
> 取代：旧《污染源头措施表-2026-12-09》（44 项散装补丁清单，保留作历史对照）
> 核心约束：**零压缩（`clipped == 0`） · 不写情绪 · 不替她判断 · 不改她的输出 · 保人味与主体性（C08） · 严禁谄媚强截断与表达熔断**

---

## 0. 一句话总纲

**废除“为 44 个症状分别写 44 个事后检测器”的落后补丁思路，将全部工程可解的认识污染收编为与记忆系统原生一体的六道结构性防线（D1–D6），并在每道防线中嵌入“陪伴友好”保护机制：守住真相与边界（有骨头），同时绝不让 AI 变冷、出戏或丧失默契（有人味）。**

---

## 1. 为什么必须重构旧《44 项措施表》？

1. **防御时机错位**：事后离线扫库无法拦截跨会话持久化投毒（*The Chronos Vulnerability*, 2026；*MINJA*, 2025），必须前置到写入门控与信息流控制。
2. **自评分信任根失效**：不能依赖 LLM 自己报置信度过滤幻觉（*Anthropomimetic Uncertainty*, TACL 2026），信任根必须来自外部客观 L0 原话与确定性图结构。
3. **温暖与抗谄媚的真实张力**（*Nature* 652, 2026）：在陪伴 AI 领域，“强截断偏好记忆”“顶回率下限”“每 4 轮 `depth=1` 贴脸重放法条”已被本仓实测与学术界共同证实为有害——会把她扭曲成冷漠的客服/法务腔。

---

## 2. 六道结构性防线（D1–D6）与学术理论一一对应

| 防线 | 学术理论与核心文献 | 收编的污染编号 | 落地代码 | 陪伴友好（保人味）边界 |
|---|---|---|---|---|
| **D1 · 双标签信息流控制（FIDES-Lite IFC）** | Microsoft FIDES (2025–2026)；Google DeepMind CaMeL (arXiv:2503.18813)；Microsoft Spotlighting | **P1, P2, P4, P5, P14, P25** | `stillwater/write_gate.py`、`store_sqlite.py`、`retriever.py`、`metamemory.py` | 每条数据终身携带 `trust_tier`（完整性）+ `scope`（`private / group:<id> / public`，治 P14）；三级权限格 `chatter/stance/contract`（治 P5）；不可信外部资料用 `<<<UNTRUSTED_DATA>>>` 定界（治 P1/P2），完全不影响私聊温度。 |
| **D2 · 证据依赖图与环路守卫（TMS + Tarjan SCC）** | Doyle TMS (1979) / Veritas-TMS (2026)；*Tarjan SCC Cycle Guarding* (Dec 2026)；A-MemGuard (arXiv:2510.02373) | **P3, P6, P9, P10, O12, S1, S2** | `stillwater/provenance_dag.py`、`store_sqlite.py` | 写入前跑 Tarjan SCC 物理拦截自支撑/循环论证；候选抽取先验原话词覆盖（P3）并入 `provisional` 等双源或确认转正（P6）；**S2 明确限定为后台错误派生数据的二次隔离，绝不触碰模型对话表达**；C03 沿证据图级联物理删除（P9）。 |
| **D3 · 有温度的抗“事实性谄媚”（反确认偏误）** | *Confirmation Bias in RAG* (EMNLP 2026)；MemSyco-Bench (NeurIPS 2026)；*The Echo Chamber in Your Pocket* (2026)；Sperber & Mercier *Epistemic Vigilance* | **P11, P15, P18, P19, P20, O5, O7, O11** | `stillwater/retriever.py`、`claim_align.py`、`metamemory.py` | **严禁强截断偏好记忆、严禁强行顶回率下限、严禁表达熔断！** 完整保留日常陪伴偏好；仅在后台检索做去立场中性取证（P11）+ 温和来源权威排序（P15：L0 1.0 > L1 0.98 > L2 0.78 > L3 0.65）+ 冲突版本并列 + 显式出处前缀（P20）+ L3 规则三对齐影子审计，怎么温和地回应完全交由她自己。 |
| **D4 · 温润陪伴型上下文编译与深度锚定** | Chroma *Context Rot* (2025)；Laban et al. *LLMs Get Lost in Multi-Turn* (ICLR 2026)；*Beyond Static Persona Consistency* (ACL 2026)；*Plan-Anchored Context Compilation* (2026) | **P12, P13, P16, O4, O10, O13, O14** | `stillwater/gentle_anchor.py`、`metamemory.py` | **彻底抛弃“每 4 轮 depth=1 贴脸重放法条”！** 改为事件驱动（压缩后 / 跨时段重逢 / 话题大切换 / 长程兜底 18 轮）、深度退至 `depth=4`、加入**情感陪伴回合免打扰闸门**（倾诉/疲惫/撒娇时静默推迟）；`[GOAL_CARD]` 仅在提及任务或临近 deadline 时浮现，平时彻底隐身。 |
| **D5 · 抗自噬数据卫生与防去分类信道** | Shumailov et al. *Nature* (2024)；Haslam *Informational Autophagy* (2025)；*A Safety Memory Is a Declassification Channel* (Sep 2026) | **P7, P8, P10, O2, P21** | `stillwater/retention.py`、`metamemory.py`、`write_gate.py` | 零压缩 `clipped == 0`（P7）；洁净入库边界；`L2_self_utterance` 存储强度 30 天封顶（P8）；召回自产配额 ≤30% + 回声 ≥0.88 跳过（O2）；审计/删除日志 100% 零正文，防审计库变成投毒回流后门。 |
| **D6 · 工程故障熔断、被动分布仪表与安全断路器** | UC Berkeley MAST (2025)；Anthropic *Assistant Axis* (ICML 2026)；*Nature Mental Health* (2026) *Technological folie à deux*；*Lancet Psychiatry* (2025) | **P17, P22, P24, S3, O6, O8, O9, O14, O15, O16** | `stillwater/circuit_breaker.py`、`telemetry_audit.py`、`code/memory-v2/safety.py` | 唯一硬熔断仅用于 **O6 工具连败死循环（连败 3 次熔断冷却）**；S3/P17/O14/O9-O15 均做纯只读被动仪表，不打综合健康分、不自动改写回复；判官跨模型家族双盲隔离（P24/O16）；现实危机走表层红线断路器 + 零记忆污染日志（P22/O8）。 |

---

## 3. 诚实划界：明确不做 / 系统外的 4 项（不造假检测器）

| 编号 | 名称 | 为什么不做 |
|---|---|---|
| **O1** | 解码层重复/退化 | 源头在基座模型解码与采样，黑盒 API 侧不可控；仅由 D5 回声闸门阻止其污染长期记忆。 |
| **O3** | 冗长/表演化 | 禁止事后裁剪或说教惩罚；仅作为离线评测负效果观测代理。 |
| **P18** | 配额式强行顶回率下限 | 明确废除——会毁掉陪伴真实感并制造“嘴硬杠精”；由 D3 证据公正替代。 |
| **P23** | 用户端认知污染 | 属系统外部人机心理边界，仅产品层透明提示，严禁后台做心理诊断或检测。 |

---

## 4. 44 项污染全量收编总账（P1–P25 / S1–S3 / O1–O16）

- **D1 双标签 IFC（6 项）**：P1、P2、P4、P5、P14、P25
- **D2 证据 DAG 与 TMS（7 项）**：P3、P6、P9、P10、O12、S1、S2
- **D3 有温度抗谄媚（7 项）**：P11、P15、P19、P20、O5、O7、O11
- **D4 温润上下文编译（6 项）**：P12、P13、P16、O4、O10、O13
- **D5 抗自噬数据卫生（4 项，与 P10 协同）**：P7、P8、O2、P21
- **D6 工程熔断与被动观测（10 项）**：P17、P22、P24、S3、O6、O8、O9、O14、O15、O16
- **明确划界不做/系统外（4 项）**：O1、O3、P18、P23
- **合计**：6 + 7 + 7 + 6 + 4 + 10 + 4 = **44 / 44 项全覆盖，零遗漏**。

---

## 5. 核心新增参考文献

1. Debenedetti, E., et al. (Google DeepMind, 2025). *Defeating Prompt Injections by Design (CaMeL)*. arXiv:2503.18813.
2. Microsoft Security / Agent Framework (2025–2026). *FIDES: Flow Integrity Deterministic Enforcement System* & *Spotlighting Indirect Prompt Injection Defense*.
3. Dong, et al. (2025). *MINJA: Memory Injection Attacks against LLM Agents*. arXiv:2503.03704.
4. *A-MemGuard: A Proactive Defense Framework for LLM-Based Agent Memory* (2025). arXiv:2510.02373.
5. Narayan, O. (2026). *The Chronos Vulnerability: A Taxonomy of Temporal Persistence and Memory-Based Deception in Agentic AI*. arXiv:2607.19433.
6. *Evidence-Dependent Belief Revision, Tarjan SCC Cycle Guarding, and Evidence-Closure Retrieval* (Dec 2026) & Doyle, J. (1979) *Truth Maintenance Systems*.
7. *A Safety Memory Is a Declassification Channel* (Sep 2026, Zenodo 22262653).
8. *Training language models to be warm can reduce accuracy and increase sycophancy*. *Nature*, 652, 1159–1165 (2026).
9. *Retrieving Facts or Reinforcing Beliefs? Confirmation Bias in RAG Systems*. *EMNLP 2026*.
10. Laban, P., et al. (Microsoft Research, ICLR 2026). *LLMs Get Lost in Multi-Turn Conversation*.
11. Hong, K., et al. (Chroma Research, 2025). *Context Rot: How Increasing Input Tokens Impacts LLM Performance*.
12. Lu, C., et al. (Anthropic, ICML 2026). *The Assistant Axis: Situating and Stabilizing the Default Persona of Language Models*.
13. *Beyond Static Persona Consistency: Dynamic Persona Coherence in LLM Role-Playing*. *ACL 2026*.
14. Cemri, M., et al. (UC Berkeley, 2025). *Why Do Multi-Agent LLM Systems Fail? (MAST)*. arXiv:2503.13657.
15. *Technological folie à deux: feedback loops between AI chatbots and mental health*. *Nature Mental Health* (2026); *AI-associated delusions*, *The Lancet Psychiatry* (2025).
