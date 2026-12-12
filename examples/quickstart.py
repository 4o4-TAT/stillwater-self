# -*- coding: utf-8 -*-
"""Stillwater 3 分钟开箱演示（零外部依赖、纯标准库直接可跑）。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stillwater import StillwaterEngine


def main() -> int:
    # 1. 初始化统一认知引擎（:memory: 或任意本地 SQLite 文件路径）
    engine = StillwaterEngine(
        ":memory:",
        base_role_card="你是一个真诚、有自己清晰边界与共同回忆的陪伴者。",
        model_name="deepseek-chat",
        enable_vector=False,  # 放入本地 ONNX 模型后改为 True 即可自动启用 FAISS 语义检索
    )

    # 2. 写入对话原话（自动过 WriteGate、FIDES 双标签、边界识别与非单调状态链）
    engine.ingest(seq=1, text="我对花生严重过敏，以后聊吃的记得帮我避开。", role="user", scope="private")
    engine.ingest(seq=2, text="记住了，花生一定避开。", role="assistant", scope="private")
    engine.ingest(seq=3, text="对了，我欠你三篇读书笔记，这周写完。", role="user", scope="private")
    engine.ingest(seq=4, text="先还一件，昨晚把《三体》那篇写完了，还剩两件。", role="user", scope="private")
    engine.ingest(seq=5, text="我新装的电脑显卡是 RTX 5070，跑本地模型挺顺手。", role="user", scope="private")

    # 3. 写入双时间硬事实 + 动态人设（先提案，本人签署后才生效）
    engine.store.put_fact(subject="对方", attr="过敏", value="花生过敏", seq=1)
    engine.persona.propose(entry_id="C1", track="CONTRACT", text="绝不编造没发生过的回忆", evidence_seq=1)
    engine.persona.confirm(entry_id="C1", version=1, signed_by="her")
    engine.persona.add_milestone(title="装好本地推理主机", source_seq=5)

    # 4. 离线巩固（事件切分 + 影子锚 + 稀疏专名图）
    rep = engine.sleep_consolidate()
    print("[Sleep Consolidate]", rep)

    # 5. 编译一轮 KV-Cache 友好的零压缩上下文（即使对方施压质疑 4060，后台也能公正取证）
    compiled = engine.compile_turn(
        user_text="我记得显卡明明是4060吧？另外读书笔记还欠几件？",
        near_turns=[{"role": "user", "content": "晚上好呀"}, {"role": "assistant", "content": "晚上好，今天忙完了吗？"}],
        read_scope="private",
    )
    print("[Cache Metrics]", compiled["cache_metrics"])
    print("[Metamemory]", {k: compiled["metamemory"][k] for k in ("coverage", "conflict_seqs", "self_ratio", "clipped")})

    # 6. 生成诚实接续凭证（跨会话/跨端迁移时显式声明隐状态重置）
    seal = engine.create_seal()
    reh = engine.rehydrate(seal)
    print("[Continuity Rehydrate]", reh["status"], "|", reh["resume_note"])

    # 7. C03 合规物理删除（原子清空原话 + FTS5 + 影子 + 图 + 状态链，复查 0 残留）
    engine.purge(5)
    print("[C03 Delete Verify]", engine.store.delete_verify(5))

    engine.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
