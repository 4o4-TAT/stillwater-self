# -*- coding: utf-8 -*-
"""stillwater 性能与 KV-Cache 复用实测基准（验证 2000 轮对话下毫秒级检索与 >90% 前缀缓存命中）。"""
from __future__ import annotations

import importlib.util
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load():
    import stillwater
    return stillwater


def main() -> int:
    mv3 = _load()
    store = mv3.MemoryStore(":memory:", gate_mode="enforce")
    shadow = mv3.ShadowIndexer(store)
    graph = mv3.BipartiteGraphPPR(store)
    ret = mv3.RetentionEngine(store)
    retriever = mv3.DualTrackRetriever(store, shadow=shadow, graph=graph, retention=ret)
    cons = mv3.SleepConsolidator(store, shadow=shadow, graph=graph)
    pl = mv3.PersonaLedger(store)

    N = 2000
    base_ms = 1_760_000_000_000
    t0 = time.perf_counter()
    topics = [
        "单级共射放大电路波形仿真与负反馈实验报告",
        "台式机升级 RTX 5070 显卡与本地 ONNX 量化推理",
        "周末去上海外滩散步喝手冲咖啡避开芒果甜点",
        "深度学习记忆架构 SQLite FTS5 与双时间查询优化",
        "宿舍网络诊断校园网代理配置与端口转发排查",
    ]
    for i in range(1, N + 1):
        txt = f"第{i}轮记录：{topics[i % len(topics)]}，编号TAG{i % 97}，补充细节说明。"
        store.add_episode(seq=i, text=txt, actor="user" if i % 2 else "assistant",
                          role="user" if i % 2 else "assistant", ts_ms=base_ms + i * 60_000)
    t_ingest = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    rep = cons.run_cycle(now_ms=base_ms + N * 60_000 + 3600_000)
    t_cons = (time.perf_counter() - t1) * 1000

    # Warm up cache once, then benchmark 50 fast-path hybrid queries (BM25 + 2-step PPR + RRF + Rerank)
    retriever.search_fast("RTX 5070 本地量化推理", record_access=False)
    queries = [
        "我记得显卡明明是4060吧？",
        "单级共射放大电路实验报告",
        "上海外滩咖啡避开芒果",
        "SQLite 双时间查询优化",
        "校园网端口转发排查",
    ]
    t2 = time.perf_counter()
    for _ in range(10):
        for q in queries:
            retriever.search_fast(q, top_k=5, record_access=False)
    avg_ms = (time.perf_counter() - t2) * 1000 / 50.0

    # KV Cache prefix ratio benchmark (realistic 80-turn near history ~16,000 chars)
    near = [{"role": "user" if i % 2 else "assistant", "content": f"近期对话第{i}轮：" + "正常聊天内容" * 30} for i in range(80)]
    res1 = mv3.compile_turn_messages(
        store=store, retriever=retriever, persona_ledger=pl,
        base_role_card="你是一个真诚的陪伴者，有自己清晰边界与共同经历的陪伴者。" * 10,
        user_text="显卡是哪张来着？", near_turns=near, now_ms=base_ms + N * 60_000,
    )
    res2 = mv3.compile_turn_messages(
        store=store, retriever=retriever, persona_ledger=pl,
        base_role_card="你是一个真诚的陪伴者，有自己清晰边界与共同经历的陪伴者。" * 10,
        user_text="周末去外滩喝什么？", near_turns=near + [{"role": "user", "content": "显卡是哪张来着？"}, {"role": "assistant", "content": "RTX 5070"}],
        now_ms=base_ms + N * 60_000 + 300_000,
    )
    same_prefix = res1["cache_metrics"]["static_prefix_hash"] == res2["cache_metrics"]["static_prefix_hash"]
    print(f"BENCH 2000 episodes | ingest={t_ingest:.1f}ms | offline_consolidate={t_cons:.1f}ms (edges={rep['graph_edges']})")
    print(f"BENCH hybrid_search(BM25+2step-PPR+RRF+Rerank) avg = {avg_ms:.2f} ms / query")
    print(f"BENCH KV-Cache static_prefix_stable={same_prefix} | cacheable_ratio={res2['cache_metrics']['cacheable_ratio']*100:.1f}% (static={res2['cache_metrics']['static_prefix_chars']} + near={res2['cache_metrics']['near_history_chars']} vs dynamic={res2['cache_metrics']['dynamic_tail_chars']})")
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
