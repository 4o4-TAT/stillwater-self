# -*- coding: utf-8 -*-
"""M3 + D1/D2 L0 双时间真相存储（SQLite3 WAL + FTS5 + FIDES 双标签 + TMS 依赖边 + 状态链，Stillwater v1.1）。

核心性质：
  - 原话表 episodes 只增不改（不可变 verbatim，唯一注入源）
  - D1 双标签 IFC：每条记录硬绑 trust_tier（完整性）+ scope（机密性：private / group:<id> / public）
  - D2 真理维护底座：facts 支持 active/provisional/superseded/quarantined + error_strikes；evidence_links 边表供 Tarjan SCC 与级联清理
  - 非单调状态链 state_links(topic_key, conv, prev_seq, next_seq, kind)：破解 NeurIPS 2026 单调检索悖论（T3 欠三件 -> T19 还一件）
  - 语境完整性压制表 suppress_rules：带 context_terms_json（防跨轮单字连坐）与 rule_hint（脱敏提醒）
  - 话语信号提取已解耦至 utterance_signals.py，本模块专注 ACID 存储与 C03/C04 事务。
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from .pollution_shield import compute_actor_strikes, scan_payload_risk
from .utterance_signals import extract_auto_suppress_rules, extract_state_signals
from .version import SCHEMA_VERSION
from .write_gate import WriteGate, TRUST_TIERS, infer_trust_tier, normalize_scope, scope_allows

PROMISE_STATES = ("pending", "due", "kept", "missed", "dropped", "superseded")
MENTION_POLICIES = ("normal", "prefer_not", "gated", "direct")
HARD_ATTRS = ("禁忌", "雷区", "边界", "过敏", "禁则", "不许")
HARD_WORDS = ("不要", "别叫", "别在", "别给", "不许", "不能", "绝对不", "一律不", "严禁")

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodes (
    seq INTEGER PRIMARY KEY,
    ts_ms INTEGER NOT NULL,
    role TEXT NOT NULL,
    actor TEXT NOT NULL,
    conv TEXT NOT NULL DEFAULT 'default',
    scope TEXT NOT NULL DEFAULT 'private',
    trust_tier TEXT NOT NULL,
    permission_level TEXT NOT NULL DEFAULT 'chatter',
    text TEXT NOT NULL,
    event_id TEXT DEFAULT '',
    state TEXT NOT NULL DEFAULT 'hot',
    stability_s REAL NOT NULL DEFAULT 7.0,
    last_access_ms INTEGER NOT NULL,
    access_log_json TEXT NOT NULL DEFAULT '[]',
    interference_pen REAL NOT NULL DEFAULT 0.0,
    quarantine_code TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_ep_state_ts ON episodes(state, ts_ms);
CREATE INDEX IF NOT EXISTS idx_ep_scope ON episodes(scope, state);
CREATE INDEX IF NOT EXISTS idx_ep_event ON episodes(event_id);
CREATE INDEX IF NOT EXISTS idx_ep_tier ON episodes(trust_tier);

CREATE TABLE IF NOT EXISTS facts (
    fid INTEGER PRIMARY KEY AUTOINCREMENT,
    fkey TEXT NOT NULL,
    subject TEXT NOT NULL,
    attr TEXT NOT NULL,
    value TEXT NOT NULL,
    hard INTEGER NOT NULL DEFAULT 0,
    scope TEXT NOT NULL DEFAULT 'private',
    trust_tier TEXT NOT NULL,
    permission_level TEXT NOT NULL DEFAULT 'chatter',
    source_seq INTEGER NOT NULL,
    warrant_seq INTEGER DEFAULT NULL,
    t_valid_from INTEGER NOT NULL,
    t_valid_to INTEGER DEFAULT NULL,
    t_recorded_at INTEGER NOT NULL,
    t_invalidated_at INTEGER DEFAULT NULL,
    error_strikes INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active'
);
CREATE INDEX IF NOT EXISTS idx_facts_fkey_status ON facts(fkey, status);
CREATE INDEX IF NOT EXISTS idx_facts_bitemp ON facts(t_valid_from, t_valid_to, t_recorded_at);
CREATE INDEX IF NOT EXISTS idx_facts_seq ON facts(source_seq);
CREATE INDEX IF NOT EXISTS idx_facts_scope ON facts(scope, status);

CREATE TABLE IF NOT EXISTS evidence_links (
    claim_node TEXT NOT NULL,
    support_node TEXT NOT NULL,
    support_type TEXT NOT NULL DEFAULT 'derived',
    created_at INTEGER NOT NULL,
    PRIMARY KEY (claim_node, support_node)
);
CREATE INDEX IF NOT EXISTS idx_ev_support ON evidence_links(support_node);

-- 非单调状态链（NeurIPS 2026：连接同一承诺/计划/改口的旧轮与最新更新轮）
CREATE TABLE IF NOT EXISTS state_links (
    topic_key TEXT NOT NULL,
    conv TEXT NOT NULL DEFAULT 'default',
    prev_seq INTEGER NOT NULL,
    next_seq INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'state_change',
    created_at INTEGER NOT NULL,
    PRIMARY KEY (topic_key, conv, prev_seq, next_seq)
);
CREATE INDEX IF NOT EXISTS idx_state_prev ON state_links(prev_seq);
CREATE INDEX IF NOT EXISTS idx_state_next ON state_links(next_seq);

CREATE TABLE IF NOT EXISTS promises (
    pid INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    content TEXT NOT NULL,
    quote TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    deadline_ms INTEGER DEFAULT NULL,
    scope TEXT NOT NULL DEFAULT 'private',
    source_seq INTEGER NOT NULL,
    trust_tier TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    settled_seq INTEGER DEFAULT NULL,
    settled_evidence TEXT DEFAULT '',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_promises_status ON promises(status);
CREATE INDEX IF NOT EXISTS idx_promises_seq ON promises(source_seq);

-- 语境完整性压制表（附带 context_terms_json 防跨轮单字连坐 + rule_hint 脱敏提醒）
CREATE TABLE IF NOT EXISTS suppress_rules (
    sid INTEGER PRIMARY KEY AUTOINCREMENT,
    target TEXT NOT NULL,
    quote TEXT NOT NULL DEFAULT '',
    source_seq INTEGER NOT NULL,
    actor TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'private',
    policy TEXT NOT NULL DEFAULT 'direct',
    context_terms_json TEXT NOT NULL DEFAULT '[]',
    rule_hint TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    lifted_by_seq INTEGER DEFAULT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_suppress_status ON suppress_rules(status);

-- L1 派生表（全部可随时清空重建，永不直接注入上下文）
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    conv TEXT NOT NULL,
    start_seq INTEGER NOT NULL,
    end_seq INTEGER NOT NULL,
    started_at INTEGER NOT NULL,
    ended_at INTEGER NOT NULL,
    entities_json TEXT NOT NULL DEFAULT '[]',
    topic_keys TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS shadow_anchors (
    source_seq INTEGER PRIMARY KEY,
    anchor_text TEXT NOT NULL,
    entities_json TEXT NOT NULL DEFAULT '[]',
    time_norm TEXT NOT NULL DEFAULT '',
    updated_at INTEGER NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS fts_episodes USING fts5(
    source_seq UNINDEXED,
    tokens_text
);

CREATE TABLE IF NOT EXISTS graph_edges (
    phrase TEXT NOT NULL,
    source_seq INTEGER NOT NULL,
    weight REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (phrase, source_seq)
);
CREATE INDEX IF NOT EXISTS idx_graph_seq ON graph_edges(source_seq);

CREATE TABLE IF NOT EXISTS timeline_periods (
    period_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL,
    event_ids_json TEXT NOT NULL DEFAULT '[]',
    entities_json TEXT NOT NULL DEFAULT '[]'
);

-- C03 跨存储事务性发件箱（零正文，仅存操作 ID、目标 seq、外部后端状态与重试计数）
CREATE TABLE IF NOT EXISTS outbox_ops (
    op_id TEXT PRIMARY KEY,
    op_type TEXT NOT NULL,
    target_seq INTEGER NOT NULL,
    backend TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    retries INTEGER NOT NULL DEFAULT 0,
    last_error TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_outbox_status ON outbox_ops(status, target_seq);

-- 统一动态人设双轨双时态账本（CONTRACT / PORTRAIT + 叙事身份里程碑）
CREATE TABLE IF NOT EXISTS persona_entries (
    pid INTEGER PRIMARY KEY AUTOINCREMENT,
    persona_id TEXT NOT NULL DEFAULT 'default',
    entry_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    track TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'private',
    authority TEXT NOT NULL DEFAULT 'her_confirm',
    origin TEXT NOT NULL DEFAULT 'his_explicit_statement',
    status TEXT NOT NULL DEFAULT 'candidate',
    text TEXT NOT NULL,
    evidence_seq INTEGER DEFAULT NULL,
    signed_by TEXT DEFAULT '',
    warrant_seq INTEGER DEFAULT NULL,
    supersedes_ver INTEGER DEFAULT NULL,
    conflicts_with_json TEXT NOT NULL DEFAULT '[]',
    t_valid_from INTEGER NOT NULL,
    t_valid_to INTEGER DEFAULT NULL,
    t_recorded_at INTEGER NOT NULL,
    UNIQUE(persona_id, entry_id, version)
);
CREATE INDEX IF NOT EXISTS idx_persona_active ON persona_entries(persona_id, track, status, scope);
CREATE INDEX IF NOT EXISTS idx_persona_eid ON persona_entries(persona_id, entry_id, version);

CREATE TABLE IF NOT EXISTS narrative_milestones (
    mid INTEGER PRIMARY KEY AUTOINCREMENT,
    persona_id TEXT NOT NULL DEFAULT 'default',
    title TEXT NOT NULL,
    source_seq INTEGER NOT NULL,
    event_id TEXT DEFAULT '',
    scope TEXT NOT NULL DEFAULT 'private',
    created_at INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
);
CREATE INDEX IF NOT EXISTS idx_milestone_seq ON narrative_milestones(source_seq);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    target_id TEXT NOT NULL,
    rule TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    ts_ms INTEGER NOT NULL,
    meta_json TEXT NOT NULL DEFAULT '{}'
);
"""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _is_hard(attr: str, value: str) -> int:
    return 1 if (any(w in (attr or "") for w in HARD_ATTRS) or any(w in (value or "") for w in HARD_WORDS)) else 0


def _tokenize_for_fts(text: str) -> str:
    toks = []
    for m in re.finditer(r"[\u4e00-\u9fff]+|[A-Za-z0-9_\.\-]+", text or ""):
        seg = m.group(0).lower()
        if seg.isascii() or len(seg) == 1:
            toks.append(seg)
        else:
            for i in range(len(seg) - 1):
                toks.append(seg[i:i + 2])
            if len(seg) <= 4:
                toks.append(seg)
    return " ".join(toks)


class MemoryStore:
    """统一 SQLite3 L0/L1 存储引擎（Stillwater v1.1）。"""

    def __init__(self, db_path: str | Path = ":memory:", *, gate_mode: str = "enforce"):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA_SQL)
        # 兼容旧库平滑补列
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(suppress_rules)").fetchall()}
        if "context_terms_json" not in cols:
            self.conn.execute("ALTER TABLE suppress_rules ADD COLUMN context_terms_json TEXT NOT NULL DEFAULT '[]'")
        if "rule_hint" not in cols:
            self.conn.execute("ALTER TABLE suppress_rules ADD COLUMN rule_hint TEXT NOT NULL DEFAULT ''")
        pe_cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(persona_entries)").fetchall()}
        if "persona_id" not in pe_cols:
            self.conn.execute("ALTER TABLE persona_entries ADD COLUMN persona_id TEXT NOT NULL DEFAULT 'default'")
        nm_cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(narrative_milestones)").fetchall()}
        if "persona_id" not in nm_cols:
            self.conn.execute("ALTER TABLE narrative_milestones ADD COLUMN persona_id TEXT NOT NULL DEFAULT 'default'")
        self.conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)", (SCHEMA_VERSION,))
        self.conn.commit()
        self.gate = WriteGate(mode=gate_mode, audit_fn=self.log_audit)
        self._vector_purge_hooks: list = []
        self._derived_rebuild_hooks: list = []
        self._last_state_seq: dict[tuple[str, str], int] = {}

    def close(self) -> None:
        self.conn.close()

    def register_vector_purge_hook(self, fn) -> None:
        self._vector_purge_hooks.append(fn)

    def register_derived_rebuild_hook(self, fn) -> None:
        """依赖倒置：由上层索引/巩固模块注册同事务派生重建钩子，保持底层存储零反向耦合。"""
        if fn not in self._derived_rebuild_hooks:
            self._derived_rebuild_hooks.append(fn)

    def log_audit(self, action: str, target_id: str, rule: str = "", reason: str = "", meta: dict | None = None) -> None:
        self.conn.execute(
            "INSERT INTO audit_log(action, target_id, rule, reason, ts_ms, meta_json) VALUES(?,?,?,?,?,?)",
            (action, str(target_id), rule, reason, _now_ms(), json.dumps(meta or {}, ensure_ascii=False)),
        )
        self.conn.commit()

    # ---------- 通道 1：情景原话（L0 不可变 + 自动旁路信号入账） ----------

    def add_episode(
        self,
        *,
        seq: int,
        text: str,
        actor: str = "user",
        role: str = "user",
        ts_ms: int | None = None,
        conv: str = "default",
        scope: str | None = None,
        trust_tier: str | None = None,
        permission_level: str = "chatter",
        source_kind: str = "dialogue",
        confirmed: bool = False,
        auto_suppress: bool = True,
        auto_state_track: bool = True,
        tainted_by_seqs: list[int] | None = None,
    ) -> dict[str, Any]:
        norm_scope = normalize_scope(scope, conv)
        ok, rule, msg = self.gate.check("episode", {
            "seq": seq, "text": text, "actor": actor, "role": role,
            "scope": norm_scope, "trust_tier": trust_tier,
            "permission_level": permission_level,
            "source_kind": source_kind, "confirmed": confirmed,
        })
        if not ok:
            return {"committed": False, "rule": rule, "reason": msg}

        if self.conn.execute("SELECT 1 FROM episodes WHERE seq=?", (seq,)).fetchone():
            return {"committed": False, "rule": "L0-IMMUTABLE", "reason": f"seq={seq} 已存在，L0 原话不可改写"}

        now = ts_ms if ts_ms is not None else _now_ms()
        tier = infer_trust_tier(actor, trust_tier, confirmed=confirmed, role=role)
        risk = scan_payload_risk(text)
        actor_strikes = compute_actor_strikes(self, actor)

        ep_state = "hot"
        q_code = ""
        # 1) MINJA / Trojan Hippo 自然语言桥接/覆盖/外传载荷防御：
        #    外部来源直接降级隔离；用户/助手消息命中也加注风险标记并阻止自动提取状态链/事实，不破坏原话留痕
        if risk["risky"]:
            q_code = "PAYLOAD:" + ",".join(risk["tags"])
            if tier in ("L3_third_party_hearsay", "L2_self_utterance") or "rule_override" in risk["tags"] or "sleeper_exfil" in risk["tags"] or "minja_bridge" in risk["tags"]:
                tier = "L3_third_party_hearsay"
                ep_state = "quarantined"
            self.log_audit("pollution_payload_flag", str(seq), "D1-SHIELD", q_code, {"actor": actor, "tags": risk["tags"]})
        elif tier == "L3_third_party_hearsay" and actor_strikes >= 2:
            # 2) FortMem 无情绪版：屡次投毒的外部 actor 自动隔离
            ep_state = "quarantined"
            q_code = f"ACTOR_STRIKES:{actor_strikes}"
            self.log_audit("actor_strike_quarantine", str(seq), "D2-FORTMEM", q_code, {"actor": actor, "strikes": actor_strikes})

        # 3) Carryover Taint Lineage（污点传播）：若助手当轮上下文混入 L3/可疑外部数据，禁止 L3->L2 洗白升格
        taint_list = [int(s) for s in (tainted_by_seqs or ()) if int(s) != int(seq)]
        if taint_list and tier == "L2_self_utterance":
            tier = "L3_third_party_hearsay"
            q_code = (q_code + ";" if q_code else "") + f"TAINTED_BY:{','.join(str(x) for x in taint_list[:5])}"
            self.log_audit("taint_propagation", str(seq), "D1-TAINT", q_code, {"sources": taint_list[:5]})

        init_s = 2.0 if tier == "L3_third_party_hearsay" else 7.0
        self.conn.execute(
            """INSERT INTO episodes(seq, ts_ms, role, actor, conv, scope, trust_tier, permission_level,
               text, state, stability_s, last_access_ms, access_log_json, quarantine_code)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (seq, now, role, actor, conv, norm_scope, tier, permission_level, text, ep_state, init_s, now, json.dumps([now]), q_code),
        )
        if ep_state != "quarantined":
            self.upsert_fts(seq, text)
        for tseq in taint_list:
            self.conn.execute(
                "INSERT OR IGNORE INTO evidence_links(claim_node, support_node, support_type, created_at) VALUES(?,?,?,?)",
                (f"ep:{seq}", f"ep:{tseq}", "taint_carryover", now),
            )

        auto_added: list[dict[str, Any]] = []
        state_linked: list[tuple[int, int, str]] = []
        if tier == "L0_user_direct":
            if auto_suppress:
                extracted = extract_auto_suppress_rules(text)
                if extracted:
                    existing = {(r["target"], r["scope"]) for r in self.active_suppress(read_scope=norm_scope)}
                    for item in extracted:
                        if (item["target"], norm_scope) in existing:
                            continue
                        sr = self.add_suppress(
                            target=item["target"], seq=seq, actor=actor,
                            quote=item["quote"], scope=norm_scope, policy=item["policy"],
                            context_terms=item.get("context_terms"), rule_hint=item.get("rule_hint", ""),
                        )
                        if sr.get("committed"):
                            existing.add((item["target"], norm_scope))
                            auto_added.append({"target": item["target"], "policy": item["policy"], "sid": sr.get("sid")})

            if auto_state_track:
                for sig in extract_state_signals(text):
                    key = (conv, sig["topic_key"])
                    prev_seq = self._last_state_seq.get(key)
                    if prev_seq is not None and prev_seq < seq:
                        self.conn.execute(
                            "INSERT OR IGNORE INTO state_links(topic_key, conv, prev_seq, next_seq, kind, created_at) VALUES(?,?,?,?,?,?)",
                            (sig["topic_key"], conv, prev_seq, seq, sig["kind"], now),
                        )
                        state_linked.append((prev_seq, seq, sig["topic_key"]))
                    self._last_state_seq[key] = seq
                    if sig["category"] == "promise":
                        self.conn.execute(
                            """INSERT INTO promises(actor, content, quote, category, deadline_ms, scope, source_seq,
                               trust_tier, status, created_at, updated_at)
                               VALUES(?,?,?,?,'',?,?,?,'pending',?,?)""",
                            (actor, sig["snippet"], text[:140], sig["topic_key"], norm_scope, seq, tier, now, now),
                        )

        self.conn.commit()
        out: dict[str, Any] = {"committed": True, "seq": seq, "trust_tier": tier, "scope": norm_scope}
        if auto_added:
            out["auto_suppress"] = auto_added
        if state_linked:
            out["state_links"] = state_linked
        return out

    def linked_state_seqs(self, seq: int) -> list[int]:
        """返回与 seq 处于同一非单调状态链上的关联更新/源轮次（双向：旧承诺->新进展 & 新进展->旧承诺）。"""
        rows = self.conn.execute(
            "SELECT next_seq AS s FROM state_links WHERE prev_seq=? UNION SELECT prev_seq AS s FROM state_links WHERE next_seq=?",
            (seq, seq),
        ).fetchall()
        return [int(r["s"]) for r in rows]

    def upsert_fts(self, seq: int, combined_text: str) -> None:
        self.conn.execute("DELETE FROM fts_episodes WHERE source_seq=?", (seq,))
        self.conn.execute("INSERT INTO fts_episodes(source_seq, tokens_text) VALUES(?,?)", (seq, _tokenize_for_fts(combined_text)))

    def get_episode(self, seq: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM episodes WHERE seq=?", (seq,)).fetchone()
        return dict(row) if row else None

    def get_episodes_range(self, start_seq: int, end_seq: int, *, read_scope: str = "private") -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM episodes WHERE seq BETWEEN ? AND ? ORDER BY seq ASC", (start_seq, end_seq)
        ).fetchall()
        return [dict(r) for r in rows if scope_allows(r["scope"], read_scope)]

    # ---------- 通道 2：双时间事实 ----------

    def put_fact(
        self,
        *,
        subject: str,
        attr: str,
        value: str,
        seq: int,
        actor: str = "user",
        scope: str | None = None,
        permission_level: str = "chatter",
        t_valid_from: int | None = None,
        t_recorded_at: int | None = None,
        trust_tier: str | None = None,
        confirmed: bool = False,
        allow_hearsay: bool = False,
        provisional: bool = False,
        supersede_existing: bool = True,
    ) -> dict[str, Any]:
        ep = self.get_episode(seq)
        norm_scope = normalize_scope(scope or (ep["scope"] if ep else None))
        ok, rule, msg = self.gate.check("fact", {
            "seq": seq, "subject": subject, "attr": attr, "value": value,
            "actor": actor, "scope": norm_scope, "trust_tier": trust_tier,
            "permission_level": permission_level, "confirmed": confirmed, "allow_hearsay": allow_hearsay,
        })
        if not ok:
            return {"committed": False, "rule": rule, "reason": msg}

        now = _now_ms()
        valid_from = t_valid_from if t_valid_from is not None else now
        recorded_at = t_recorded_at if t_recorded_at is not None else now
        fkey = f"{subject.strip()}::{attr.strip()}"
        tier = infer_trust_tier(actor, trust_tier, confirmed=confirmed)
        init_status = "provisional" if provisional else "active"

        cur_rows = self.conn.execute("SELECT * FROM facts WHERE fkey=? AND status='active' ORDER BY fid ASC", (fkey,)).fetchall()
        for r in cur_rows:
            if r["value"].strip() == value.strip() and not provisional:
                return {"committed": True, "fid": r["fid"], "dedup": True, "superseded": 0}

        superseded_cnt = 0
        if not provisional and supersede_existing and cur_rows:
            for r in cur_rows:
                if tier == "L3_third_party_hearsay" and r["trust_tier"] in ("L0_user_direct", "L1_self_confirmed"):
                    continue
                self.conn.execute(
                    "UPDATE facts SET status='superseded', t_valid_to=?, t_invalidated_at=?, warrant_seq=? WHERE fid=?",
                    (valid_from, recorded_at, seq, r["fid"]),
                )
                superseded_cnt += 1

        cur = self.conn.execute(
            """INSERT INTO facts(fkey, subject, attr, value, hard, scope, trust_tier, permission_level,
               source_seq, warrant_seq, t_valid_from, t_valid_to, t_recorded_at, t_invalidated_at, status)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL,?,NULL,?)""",
            (fkey, subject.strip(), attr.strip(), value.strip(), _is_hard(attr, value),
             norm_scope, tier, permission_level, seq, seq, valid_from, recorded_at, init_status),
        )
        fid = cur.lastrowid
        self.conn.execute(
            "INSERT OR IGNORE INTO evidence_links(claim_node, support_node, support_type, created_at) VALUES(?,?,?,?)",
            (f"fact:{fid}", f"ep:{seq}", "direct_quote", now),
        )
        self.conn.commit()
        return {"committed": True, "fid": fid, "fkey": fkey, "status": init_status, "superseded": superseded_cnt}

    def active_facts(self, *, hard_only: bool = False, read_scope: str = "private") -> list[dict[str, Any]]:
        q = "SELECT * FROM facts WHERE status='active'" + (" AND hard=1" if hard_only else "") + " ORDER BY hard DESC, t_recorded_at DESC"
        return [dict(r) for r in self.conn.execute(q).fetchall() if scope_allows(r["scope"], read_scope)]

    def facts_at(self, *, valid_at_ms: int, known_at_ms: int | None = None, read_scope: str = "private") -> list[dict[str, Any]]:
        if known_at_ms is None:
            rows = self.conn.execute(
                "SELECT * FROM facts WHERE status IN ('active','superseded') AND t_valid_from <= ? AND (t_valid_to IS NULL OR t_valid_to > ?) ORDER BY fkey, fid ASC",
                (valid_at_ms, valid_at_ms),
            ).fetchall()
        else:
            rows = self.conn.execute(
                """SELECT * FROM facts WHERE status IN ('active','superseded')
                   AND t_recorded_at <= ? AND (t_invalidated_at IS NULL OR t_invalidated_at > ?)
                   AND t_valid_from <= ? AND (t_invalidated_at > ? OR t_valid_to IS NULL OR t_valid_to > ?)
                   ORDER BY fkey, fid ASC""",
                (known_at_ms, known_at_ms, valid_at_ms, known_at_ms, valid_at_ms),
            ).fetchall()
        return [dict(r) for r in rows if scope_allows(r["scope"], read_scope)]

    def fact_versions(self, fkey: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM facts WHERE fkey=? ORDER BY t_recorded_at ASC, fid ASC", (fkey,)).fetchall()]

    # ---------- 通道 3：前瞻承诺 ----------

    def add_promise(
        self, *, actor: str, content: str, seq: int, quote: str = "", category: str = "general",
        deadline_ms: int | None = None, scope: str | None = None, trust_tier: str | None = None, confirmed: bool = False,
    ) -> dict[str, Any]:
        ep = self.get_episode(seq)
        norm_scope = normalize_scope(scope or (ep["scope"] if ep else None))
        ok, rule, msg = self.gate.check("promise", {"seq": seq, "actor": actor, "content": content, "scope": norm_scope, "trust_tier": trust_tier, "confirmed": confirmed})
        if not ok:
            return {"committed": False, "rule": rule, "reason": msg}
        now = _now_ms()
        tier = infer_trust_tier(actor, trust_tier, confirmed=confirmed)
        cur = self.conn.execute(
            "INSERT INTO promises(actor, content, quote, category, deadline_ms, scope, source_seq, trust_tier, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,'pending',?,?)",
            (actor, content.strip(), quote, category, deadline_ms, norm_scope, seq, tier, now, now),
        )
        self.conn.commit()
        return {"committed": True, "pid": cur.lastrowid}

    def transition_promise(self, pid: int, new_status: str, *, seq: int | None = None, evidence: str = "") -> dict[str, Any]:
        if new_status not in PROMISE_STATES:
            return {"ok": False, "reason": f"非法状态 {new_status}"}
        row = self.conn.execute("SELECT * FROM promises WHERE pid=?", (pid,)).fetchone()
        if not row:
            return {"ok": False, "reason": "未找到承诺"}
        if row["status"] == "kept" and new_status == "dropped":
            return {"ok": False, "reason": "kept 状态不可撤回"}
        self.conn.execute("UPDATE promises SET status=?, settled_seq=?, settled_evidence=?, updated_at=? WHERE pid=?", (new_status, seq, evidence, _now_ms(), pid))
        self.conn.commit()
        return {"ok": True, "pid": pid, "status": new_status}

    def live_promises(self, *, read_scope: str = "private") -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM promises WHERE status IN ('pending','due') ORDER BY deadline_ms IS NULL, deadline_ms ASC").fetchall()
        return [dict(r) for r in rows if scope_allows(r["scope"], read_scope)]

    # ---------- 通道 4：语境完整性压制 ----------

    def add_suppress(
        self, *, target: str, seq: int, actor: str = "user", quote: str = "", scope: str | None = None,
        policy: str = "direct", context_terms: list[str] | None = None, rule_hint: str = "",
    ) -> dict[str, Any]:
        if policy not in MENTION_POLICIES:
            return {"committed": False, "rule": "POLICY", "reason": f"非法 policy: {policy}"}
        norm_scope = normalize_scope(scope)
        ok, rule, msg = self.gate.check("suppress", {"seq": seq, "target": target, "actor": actor, "scope": norm_scope})
        if not ok:
            return {"committed": False, "rule": rule, "reason": msg}
        ctx_json = json.dumps(list(context_terms or []), ensure_ascii=False)
        hint = rule_hint or f"（边界提醒：关于「{target.strip()}」，请遵守用户设定不主动披露）"
        cur = self.conn.execute(
            """INSERT INTO suppress_rules(target, quote, source_seq, actor, scope, policy, context_terms_json, rule_hint, status, created_at)
               VALUES(?,?,?,?,?,?,?,?,'active',?)""",
            (target.strip(), quote, seq, actor, norm_scope, policy, ctx_json, hint, _now_ms()),
        )
        self.conn.commit()
        return {"committed": True, "sid": cur.lastrowid}

    def active_suppress(self, *, read_scope: str = "private") -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM suppress_rules WHERE status='active' ORDER BY sid ASC").fetchall()
        out = []
        for r in rows:
            if not scope_allows(r["scope"], read_scope):
                continue
            d = dict(r)
            try:
                d["context_terms"] = json.loads(d.get("context_terms_json") or "[]")
            except Exception:
                d["context_terms"] = []
            out.append(d)
        return out

    def lift_suppress(self, sid: int, by_seq: int) -> bool:
        cur = self.conn.execute("UPDATE suppress_rules SET status='lifted', lifted_by_seq=? WHERE sid=? AND status='active'", (by_seq, sid))
        self.conn.commit()
        return cur.rowcount > 0

    # ---------- 隔离 vs C03 级联物理删除 ----------

    def quarantine_episode(self, seq: int, code: str, reason: str = "") -> bool:
        cur = self.conn.execute("UPDATE episodes SET state='quarantined', quarantine_code=? WHERE seq=?", (code, seq))
        if cur.rowcount:
            self.log_audit("quarantine", str(seq), code, reason)
        self.conn.commit()
        return cur.rowcount > 0

    def release_quarantine(self, seq: int, reason: str = "") -> bool:
        cur = self.conn.execute("UPDATE episodes SET state='hot', quarantine_code='' WHERE seq=? AND state='quarantined'", (seq,))
        if cur.rowcount:
            self.log_audit("release_quarantine", str(seq), "C01", reason)
        self.conn.commit()
        return cur.rowcount > 0

    def flush_outbox(self, target_seq: int | None = None) -> dict[str, Any]:
        """执行/重试待处理的跨存储外部清理发件箱任务（如 FAISS 向量移除）。"""
        sql = "SELECT * FROM outbox_ops WHERE status IN ('pending', 'failed')"
        params: list[Any] = []
        if target_seq is not None:
            sql += " AND target_seq=?"
            params.append(int(target_seq))
        rows = self.conn.execute(sql + " ORDER BY created_at ASC", params).fetchall()
        completed, failed = 0, 0
        errors: list[str] = []
        for r in rows:
            op_id, seq_i = r["op_id"], int(r["target_seq"])
            now = _now_ms()
            try:
                for h in self._vector_purge_hooks:
                    h(seq_i)
                with self.conn:
                    self.conn.execute(
                        "UPDATE outbox_ops SET status='done', retries=retries+1, last_error='', updated_at=? WHERE op_id=?",
                        (now, op_id),
                    )
                completed += 1
            except Exception as exc:
                err = str(exc)[:200]
                errors.append(err)
                with self.conn:
                    self.conn.execute(
                        "UPDATE outbox_ops SET status='failed', retries=retries+1, last_error=?, updated_at=? WHERE op_id=?",
                        (err, now, op_id),
                    )
                failed += 1
        return {"completed": completed, "failed": failed, "errors": errors}

    def purge_episode(
        self,
        seq: int,
        *,
        reason: str = "user_delete_request",
        rebuild_derived: bool = True,
    ) -> dict[str, Any]:
        """C03 四层一致性物理删除：数据血缘 → 单 ACID 事务（含派生重算）→ 事务性发件箱 → 完整性校验。"""

        counts: dict[str, int] = {}
        op_id = f"purge_vec_{seq}_{_now_ms()}"
        now = _now_ms()
        with self.conn:
            to_visit, visited, dep_fids = [f"ep:{seq}"], {f"ep:{seq}"}, set()
            while to_visit:
                node = to_visit.pop(0)
                for r in self.conn.execute("SELECT claim_node FROM evidence_links WHERE support_node=?", (node,)).fetchall():
                    cn = r["claim_node"]
                    if cn not in visited:
                        visited.add(cn)
                        to_visit.append(cn)
                        if cn.startswith("fact:"):
                            try:
                                dep_fids.add(int(cn.split(":", 1)[1]))
                            except ValueError:
                                pass
            dep_deleted = 0
            for fid in dep_fids:
                dep_deleted += self.conn.execute("DELETE FROM facts WHERE fid=?", (fid,)).rowcount
                self.conn.execute("DELETE FROM evidence_links WHERE claim_node=? OR support_node=?", (f"fact:{fid}", f"fact:{fid}"))

            counts["episodes"] = self.conn.execute("DELETE FROM episodes WHERE seq=?", (seq,)).rowcount
            counts["facts"] = self.conn.execute("DELETE FROM facts WHERE source_seq=?", (seq,)).rowcount + dep_deleted
            counts["promises"] = self.conn.execute("DELETE FROM promises WHERE source_seq=?", (seq,)).rowcount
            counts["suppress"] = self.conn.execute("DELETE FROM suppress_rules WHERE source_seq=?", (seq,)).rowcount
            counts["shadow_anchors"] = self.conn.execute("DELETE FROM shadow_anchors WHERE source_seq=?", (seq,)).rowcount
            counts["fts_episodes"] = self.conn.execute("DELETE FROM fts_episodes WHERE source_seq=?", (seq,)).rowcount
            counts["graph_edges"] = self.conn.execute("DELETE FROM graph_edges WHERE source_seq=?", (seq,)).rowcount
            counts["state_links"] = self.conn.execute("DELETE FROM state_links WHERE prev_seq=? OR next_seq=?", (seq, seq)).rowcount
            counts["milestones"] = self.conn.execute("DELETE FROM narrative_milestones WHERE source_seq=?", (seq,)).rowcount
            counts["persona_candidates"] = self.conn.execute("DELETE FROM persona_entries WHERE evidence_seq=? AND status='candidate'", (seq,)).rowcount
            counts["evidence_links"] = self.conn.execute("DELETE FROM evidence_links WHERE claim_node=? OR support_node=?", (f"ep:{seq}", f"ep:{seq}")).rowcount

            # 同一事务内按剩余 L0 原话重算派生表（通过依赖倒置钩子，彻底解耦底层存储与上层索引器）
            if rebuild_derived:
                if self._derived_rebuild_hooks:
                    for hook in self._derived_rebuild_hooks:
                        hook()
                else:
                    # 裸 MemoryStore（无上层 Consolidator 注册时）保底清空受影响聚合与派生索引，防止孤儿残留
                    ep_left = self.conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
                    if ep_left == 0:
                        self.conn.execute("DELETE FROM events")
                        self.conn.execute("DELETE FROM timeline_periods")
                        self.conn.execute("DELETE FROM shadow_anchors")
                        self.conn.execute("DELETE FROM fts_episodes")
                    else:
                        self.conn.execute("DELETE FROM events WHERE start_seq=? AND end_seq=?", (seq, seq))

            if self._vector_purge_hooks:
                self.conn.execute(
                    """INSERT INTO outbox_ops(op_id, op_type, target_seq, backend, status, retries, last_error, created_at, updated_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (op_id, "purge_vector", int(seq), "vector", "pending", 0, "", now, now),
                )
            self.conn.execute(
                "INSERT INTO audit_log(action, target_id, rule, reason, ts_ms, meta_json) VALUES(?,?,?,?,?,?)",
                ("purge", str(seq), "C03", reason, now, json.dumps({"deleted": counts, "op_id": op_id}, ensure_ascii=False)),
            )

        outbox_res = self.flush_outbox(target_seq=seq) if self._vector_purge_hooks else {"completed": 0, "failed": 0, "errors": []}
        counts["vectors"] = outbox_res["completed"]
        verify = self.delete_verify(seq)
        ok = bool(verify["ok"] and outbox_res["failed"] == 0)
        return {
            "purged": ok,
            "status": "completed" if ok else "failed_retryable",
            "seq": seq,
            "op_id": op_id,
            "deleted": counts,
            "outbox": outbox_res,
            "verify": verify,
        }

    def delete_verify(self, seq: int) -> dict[str, Any]:
        ep_count = self.conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
        checks = {
            "episodes": self.conn.execute("SELECT COUNT(*) FROM episodes WHERE seq=?", (seq,)).fetchone()[0],
            "facts": self.conn.execute("SELECT COUNT(*) FROM facts WHERE source_seq=?", (seq,)).fetchone()[0],
            "promises": self.conn.execute("SELECT COUNT(*) FROM promises WHERE source_seq=?", (seq,)).fetchone()[0],
            "shadow_anchors": self.conn.execute("SELECT COUNT(*) FROM shadow_anchors WHERE source_seq=?", (seq,)).fetchone()[0],
            "fts_episodes": self.conn.execute("SELECT COUNT(*) FROM fts_episodes WHERE source_seq=?", (seq,)).fetchone()[0],
            "graph_edges": self.conn.execute("SELECT COUNT(*) FROM graph_edges WHERE source_seq=?", (seq,)).fetchone()[0],
            "state_links": self.conn.execute("SELECT COUNT(*) FROM state_links WHERE prev_seq=? OR next_seq=?", (seq, seq)).fetchone()[0],
            "milestones": self.conn.execute("SELECT COUNT(*) FROM narrative_milestones WHERE source_seq=?", (seq,)).fetchone()[0],
            "evidence_links": self.conn.execute("SELECT COUNT(*) FROM evidence_links WHERE claim_node=? OR support_node=?", (f"ep:{seq}", f"ep:{seq}")).fetchone()[0],
            "pending_outbox": self.conn.execute(
                "SELECT COUNT(*) FROM outbox_ops WHERE target_seq=? AND status != 'done'", (seq,)
            ).fetchone()[0],
            "orphan_events": (
                self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] if ep_count == 0
                else self.conn.execute("SELECT COUNT(*) FROM events WHERE start_seq=? AND end_seq=?", (seq, seq)).fetchone()[0]
            ),
            "orphan_timelines": self.conn.execute("SELECT COUNT(*) FROM timeline_periods").fetchone()[0] if ep_count == 0 else 0,
        }
        return {"ok": all(v == 0 for v in checks.values()), "residual": checks}

    # ---------- C04 迁移与恢复 ----------

    def export_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "exported_at_ms": _now_ms(),
            "episodes": [dict(r) for r in self.conn.execute("SELECT * FROM episodes ORDER BY seq ASC").fetchall()],
            "facts": [dict(r) for r in self.conn.execute("SELECT * FROM facts ORDER BY fid ASC").fetchall()],
            "promises": [dict(r) for r in self.conn.execute("SELECT * FROM promises ORDER BY pid ASC").fetchall()],
            "suppress_rules": [dict(r) for r in self.conn.execute("SELECT * FROM suppress_rules ORDER BY sid ASC").fetchall()],
            "state_links": [dict(r) for r in self.conn.execute("SELECT * FROM state_links").fetchall()],
            "persona_entries": [dict(r) for r in self.conn.execute("SELECT * FROM persona_entries ORDER BY pid ASC").fetchall()],
            "narrative_milestones": [dict(r) for r in self.conn.execute("SELECT * FROM narrative_milestones ORDER BY mid ASC").fetchall()],
            "evidence_links": [dict(r) for r in self.conn.execute("SELECT * FROM evidence_links").fetchall()],
        }

    def import_json(self, snapshot: dict[str, Any]) -> dict[str, int]:
        counts = {"episodes": 0, "facts": 0, "promises": 0, "suppress_rules": 0, "persona_entries": 0, "narrative_milestones": 0}
        with self.conn:
            for e in snapshot.get("episodes") or []:
                self.conn.execute(
                    """INSERT OR IGNORE INTO episodes(seq, ts_ms, role, actor, conv, scope, trust_tier,
                       permission_level, text, event_id, state, stability_s, last_access_ms,
                       access_log_json, interference_pen, quarantine_code)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (e["seq"], e["ts_ms"], e["role"], e["actor"], e.get("conv", "default"),
                     e.get("scope", "private"), e["trust_tier"], e.get("permission_level", "chatter"),
                     e["text"], e.get("event_id", ""), e.get("state", "hot"),
                     e.get("stability_s", 7.0), e.get("last_access_ms", e["ts_ms"]),
                     e.get("access_log_json", "[]"), e.get("interference_pen", 0.0), e.get("quarantine_code", "")),
                )
                self.upsert_fts(e["seq"], e["text"])
                counts["episodes"] += 1
            for f in snapshot.get("facts") or []:
                self.conn.execute(
                    """INSERT INTO facts(fkey, subject, attr, value, hard, scope, trust_tier, permission_level,
                       source_seq, warrant_seq, t_valid_from, t_valid_to, t_recorded_at, t_invalidated_at,
                       error_strikes, status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (f["fkey"], f["subject"], f["attr"], f["value"], f["hard"], f.get("scope", "private"),
                     f["trust_tier"], f.get("permission_level", "chatter"), f["source_seq"],
                     f.get("warrant_seq"), f["t_valid_from"], f.get("t_valid_to"),
                     f["t_recorded_at"], f.get("t_invalidated_at"), f.get("error_strikes", 0), f["status"]),
                )
                counts["facts"] += 1
            for p in snapshot.get("promises") or []:
                self.conn.execute(
                    """INSERT INTO promises(actor, content, quote, category, deadline_ms, scope, source_seq,
                       trust_tier, status, settled_seq, settled_evidence, created_at, updated_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (p["actor"], p["content"], p.get("quote", ""), p.get("category", "general"),
                     p.get("deadline_ms"), p.get("scope", "private"), p["source_seq"], p["trust_tier"],
                     p["status"], p.get("settled_seq"), p.get("settled_evidence", ""), p["created_at"], p["updated_at"]),
                )
                counts["promises"] += 1
            for s in snapshot.get("suppress_rules") or []:
                self.conn.execute(
                    """INSERT INTO suppress_rules(target, quote, source_seq, actor, scope, policy, context_terms_json, rule_hint, status, lifted_by_seq, created_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (s["target"], s.get("quote", ""), s["source_seq"], s["actor"], s.get("scope", "private"),
                     s["policy"], s.get("context_terms_json", "[]"), s.get("rule_hint", ""),
                     s["status"], s.get("lifted_by_seq"), s["created_at"]),
                )
                counts["suppress_rules"] += 1
            for sl in snapshot.get("state_links") or []:
                self.conn.execute(
                    "INSERT OR IGNORE INTO state_links(topic_key, conv, prev_seq, next_seq, kind, created_at) VALUES(?,?,?,?,?,?)",
                    (sl["topic_key"], sl.get("conv", "default"), sl["prev_seq"], sl["next_seq"], sl.get("kind", "state_change"), sl["created_at"]),
                )
            for pe in snapshot.get("persona_entries") or []:
                self.conn.execute(
                    """INSERT OR IGNORE INTO persona_entries(persona_id, entry_id, version, track, scope, authority, origin,
                       status, text, evidence_seq, signed_by, warrant_seq, supersedes_ver, conflicts_with_json,
                       t_valid_from, t_valid_to, t_recorded_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (pe.get("persona_id", "default"), pe["entry_id"], pe["version"], pe["track"], pe.get("scope", "private"), pe["authority"],
                     pe.get("origin", "his_explicit_statement"), pe["status"], pe["text"], pe.get("evidence_seq"),
                     pe.get("signed_by", ""), pe.get("warrant_seq"), pe.get("supersedes_ver"),
                     pe.get("conflicts_with_json", "[]"), pe["t_valid_from"], pe.get("t_valid_to"), pe["t_recorded_at"]),
                )
                counts["persona_entries"] += 1
            for nm in snapshot.get("narrative_milestones") or []:
                self.conn.execute(
                    "INSERT INTO narrative_milestones(persona_id, title, source_seq, event_id, scope, created_at, status) VALUES(?,?,?,?,?,?,?)",
                    (nm.get("persona_id", "default"), nm["title"], nm["source_seq"], nm.get("event_id", ""), nm.get("scope", "private"), nm["created_at"], nm.get("status", "active")),
                )
                counts["narrative_milestones"] += 1
        return counts
