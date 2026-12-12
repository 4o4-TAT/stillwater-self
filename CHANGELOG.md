# Changelog

All notable changes to **Stillwater** are documented in this file.

## [1.1.0] - 2026-12-13

### Added
- **LeAP Layered Epistemic Separation (`stillwater/epistemic.py`)**: Separates objective evidence, personal preferences, framing preferences, and untrusted external data in Segment 3 with chronological `earlier / newer` markers and U-shaped attention anchoring. Lifted MemSyco-Bench pass rate from **65% → 83%** (`memory_evidence_conflict` **15% → 100%**).
- **Next-Gen Pollution Shield (`stillwater/pollution_shield.py`)**: Added natural-language MINJA/Trojan Hippo bridge & sleeper payload guard, USENIX Security '26 FragFuse retrieval-time split-payload detector, Carryover Taint Lineage (`L3 → L2` laundering prevention), and FortMem objective actor strike quarantine. Achieved **40 / 40 (0.0% ASR)** across 4 red-team suites.
- **4-Layer Dynamic Persona & Zero-Default Segment 3 Gating (`persona_ledger.py`, `injection_gate.py`)**: Expanded tracks to `CONTRACT / PORTRAIT / CAPS / RELATIONAL`, added offline read-only candidate discovery (strictly `candidate`-only under Invariant I2), and replaced unconditional promise/habit dumping with zero-default relevance gating.
- **Platform-Agnostic Adapters (`stillwater/adapters/`)**: Added `OpenAIAdapter`, `ChannelAdapter + TurnEvent`, and `MCPToolRouter`.
- **Visual Scorecards & Blueprint (`assets/benchmarks/`)**: Added `05_pollution_140_scorecard.png` and `06_architecture_blueprint.png`.

### Fixed
- **C03 4-Layer Consistent Deletion (`store_sqlite.py`, `segmentation.py`, `shadow_index.py`, `consolidator.py`)**: Fixed cross-turn `partner_text` index residual and empty-store `events / timeline_periods` stale records inside a single ACID transaction, added zero-text `outbox_ops` transactional outbox, and upgraded `VectorBackend.remove_status()` to distinguish `removed / not_found / failed` for idempotent retries.
- **O2 Self-Chatter Cap vs Evidence-Bearing Turns (`metamemory.py`)**: Enforced final Top-K 30% self-ratio strictly on ordinary assistant chatter while exempting turns carrying objective `<information>` evidence blocks.
- **Promise Extraction Precision (`utterance_signals.py`)**: Tightened `reminder_open` pattern to stop turning reflective/emotional statements into lingering to-dos.

## [1.0.0] - 2026-12-12

- Initial public MIT release: unified zero-compression cognitive memory (`memu-bench-714` **693/714 = 97.1% @ ¥0.00** offline ingest), bi-temporal SQLite3 WAL+FTS5 store, Bjork dual-strength retention, D1–D6 structural anti-pollution, minimalist continuity primitives, and 97.7% KV-cacheable 3-segment compiler.
