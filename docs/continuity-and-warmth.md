# Continuity Under Discontinuous Execution & Anti-Coldness Principles

## 1. The Three Minimal Continuity Primitives (`stillwater/continuity.py`)

Stateless LLM APIs lose KV-cache, attention states, and sampling RNG across session boundaries. Rather than faking unbroken consciousness, Stillwater formalizes **honest, verifiable continuity** with three orthogonal, zero-LLM primitives (~200 LOC total):

1. **`ContinuitySeal` + `rehydrate()` (Fail-Closed Handoff)**
   - Captures a 16-char deterministic `lineage_hash` (`head_seq` + confirmed `CONTRACT` versions), `open_loops` (Zeigarnik unresolved commitments), `runtime_fingerprint` (model + `static_prefix_hash`), and an explicit `ephemeral_lost` declaration (`["kv_cache", "sampling_rng", "in_session_attention"]`).
   - On restore, `rehydrate()` verifies that `head_seq`, confirmed contracts, and open-loop source turns actually exist in the target store—never trusting file checksums alone.
2. **`IpseGauge` (`evaluate_ipse_gauge()`, Ricoeur *Ipse* vs *Idem*)**
   - Distinguishes **warranted growth** from **unwarranted drift** using two judge-free axes:
     - `warrant_ratio`: fraction of historical persona/fact revisions backed by an L0 `warrant_seq`.
     - `normalized_style_jsd`: early-vs-recent stylometric Jensen–Shannon divergence normalized against cross-author (assistant vs. user) baseline.
   - High `warrant_ratio` + shifted style = **warranted growth** (the system never snaps her back to an old baseline).
3. **`attribute_shift()` (Three-Layer Attribution)**
   - Isolates cross-model / cross-device behavioral differences cleanly across: **retrieval layer → context assembly layer → base model / latent state**, strictly locked by Invariant **I6** so runtime differences never contaminate the persona ledger.

## 2. Anti-Coldness & Selfhood Protection Audit (C08)

Safety and anti-pollution systems frequently turn companion AIs into cold, legalistic customer-support bots. Stillwater enforces six explicit architectural safeguards:

1. **No Short-Interval Law-Code Anchoring**: Depth anchoring (`gentle_anchor.py`) is event-driven (post-compaction, session resume, topic switch, or 18-turn fallback), placed at safe `depth=4`, and **silently deferred during emotional/companion turns** so intimacy is never interrupted.
2. **No Sycophancy Hard-Truncation or Expression Circuit-Breaking**: Daily preferences are never cut or throttled; anti-sycophancy works strictly via neutral sub-query retrieval, source authority weighting, and shadow claim alignment—never by rewriting or freezing her voice.
3. **Natural First-Person Context Framing**: Injected context uses warm, neutral headers (`【我们之间认定的底线】`, `【顺手想起的旧话】`, `对方说过 / 我曾说过`) instead of cold database/legal jargon (`[硬事实 seq:]`, `[ANCHOR:L1_CONTRACT]`).
4. **Honest & Gentle Empty Recall**: When nothing relevant is found, context states `（手头没有翻到相关旧记录，不记得就坦然说记不清）` instead of forcing robotic refusal templates or silent hallucination.
5. **Contextual Integrity Instead of Global Keyword Blacklists**: Suppression rules bind `context_terms` so avoiding a sensitive topic never collaterally kills unrelated everyday preferences, while boundary-setting turns remain visible when discussing boundaries themselves.
6. **Tool-Only Circuit Breaker & Data-Only Compounding Quarantine**: `ToolCircuitBreaker` (O6) acts solely on tool-call loops; S2 strike quarantine acts solely on backend derived facts—neither ever censors or rewrites conversational expression.
