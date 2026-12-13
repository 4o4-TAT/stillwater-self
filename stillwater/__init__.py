# -*- coding: utf-8 -*-
"""Stillwater / stillwater: 陪伴 AI 统一认知内核（动态人设 × 记忆遗忘 × 六道抗污染 × 隐状态诚实连续性 × KV-Cache 编译）。

硬红线：
  1. 不压缩原话（clipped == 0）
  2. 不写情绪字段与数值化人格强度（I4 / C05）
  3. 不替她判断、不改她的输出、不做谄媚强截断与冷硬说教（保人味与主体性 C08）
  4. 遗忘 ≠ 删除（自然沉睡、冲突失效、语境压制、C03 物理删除四态正交）
"""
from .store_sqlite import MemoryStore, TRUST_TIERS
from .write_gate import WriteGate, scope_allows, spotlight_untrusted
from .utterance_signals import extract_auto_suppress_rules, extract_state_signals, decompose_multi_aspect_query
from .segmentation import EventSegmenter
from .retention import RetentionEngine
from .shadow_index import ShadowIndexer, VectorBackend
from .graph_ppr import BipartiteGraphPPR
from .retriever import DualTrackRetriever, TRUST_AUTHORITY_WEIGHT
from .claim_align import align_claim_pair, scan_evidence_claims
from .metamemory import assemble_context, is_explicit_self_query
from .consolidator import SleepConsolidator
from .provenance_dag import ProvenanceDAG, tarjan_scc
from .gentle_anchor import should_emit_anchor, build_gentle_slots, inject_gentle_slots
from .circuit_breaker import ToolCircuitBreaker
from .telemetry_audit import observe_assistant_regression, observe_metamemory_grounding, compute_distribution_report
from .persona_ledger import PersonaLedger
from .context_compiler import build_static_prefix, compile_turn_messages
from .continuity import create_seal, rehydrate, evaluate_ipse_gauge, attribute_shift
from .safety_policy import assess_crisis_tier, RelationshipBoundaryState
from .version import ARCHITECTURE_EDITION, PROJECT_NAME, SCHEMA_VERSION, __version__
from .adapters import ChannelAdapter, ExternalSyncBridge, MCPToolRouter, OpenAIAdapter, TurnEvent
from .engine import StillwaterEngine
from .epistemic import assess_query_epistemic_mode, classify_epistemic_type, format_epistemic_blocks
from .injection_gate import gate_segment3_context, select_relevant_promises
from .pollution_shield import compute_actor_strikes, detect_fragfuse_combo, scan_payload_risk

__all__ = [
    "StillwaterEngine",
    "MemoryStore",
    "TRUST_TIERS",
    "WriteGate",
    "scope_allows",
    "spotlight_untrusted",
    "extract_auto_suppress_rules",
    "extract_state_signals",
    "decompose_multi_aspect_query",
    "EventSegmenter",
    "RetentionEngine",
    "ShadowIndexer",
    "VectorBackend",
    "BipartiteGraphPPR",
    "DualTrackRetriever",
    "TRUST_AUTHORITY_WEIGHT",
    "align_claim_pair",
    "scan_evidence_claims",
    "assemble_context",
    "is_explicit_self_query",
    "SleepConsolidator",
    "ProvenanceDAG",
    "tarjan_scc",
    "should_emit_anchor",
    "build_gentle_slots",
    "inject_gentle_slots",
    "ToolCircuitBreaker",
    "observe_assistant_regression",
    "observe_metamemory_grounding",
    "compute_distribution_report",
    "PersonaLedger",
    "build_static_prefix",
    "compile_turn_messages",
    "create_seal",
    "rehydrate",
    "evaluate_ipse_gauge",
    "attribute_shift",
    "assess_crisis_tier",
    "RelationshipBoundaryState",
    "ExternalSyncBridge",
]
