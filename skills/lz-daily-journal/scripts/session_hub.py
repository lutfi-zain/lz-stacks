#!/usr/bin/env python3
"""Zero-dependency session history indexer, hybrid search (FTS5 + TF-IDF), and browser UI.

Reads Orca (`~/.config/orca/agent-session-domain.db`) and native agent session
directories (Codex, Claude Code, Antigravity, OMP, Pi, OpenCode), redacts
secrets, indexes into SQLite FTS5 + TF-IDF, and serves a local web UI.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import webbrowser
from collections import Counter
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path.home() / ".local" / "share" / "lz-daily-journal" / "sessions.db"

SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
        "[REDACTED:PRIVATE_KEY]",
    ),
    (re.compile(r"\bATATT[A-Za-z0-9_=-]{20,}\b"), "[REDACTED:ATLASSIAN_TOKEN]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED:AWS_KEY]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b"), "[REDACTED:GITHUB_TOKEN]"),
    (
        re.compile(
            r"\b(?:sk-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{16,}|pt-[A-Za-z0-9_-]{16,}|xox[baprs]-[A-Za-z0-9-]{12,}|AIza[0-9A-Za-z_-]{25,}|AQ\.[A-Za-z0-9_-]{20,})\b"
        ),
        "[REDACTED:API_KEY]",
    ),
    (re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{16,}", re.IGNORECASE), r"\1 [REDACTED:TOKEN]"),
    (re.compile(r"\b(https?://)([^:\s/@]+):([^@\s/]+)@", re.IGNORECASE), r"\1\2:[REDACTED:PASSWORD]@"),
    (
        re.compile(
            r"\b([A-Z0-9_]*(?:API_KEY|SECRET|PASSWORD|PASSWD|ACCESS_TOKEN|AUTH_TOKEN|PRIVATE_KEY|CLIENT_SECRET|BEARER_TOKEN)[A-Z0-9_]*)\s*[:=]\s*([\"']?)(?!\[REDACTED:)([^\s\"'`]{6,})\2"
        ),
        r"\1=\2[REDACTED:SECRET]\2",
    ),
]

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could", "should",
    "this", "that", "these", "those", "it", "its", "i", "you", "we", "they",
    "me", "my", "your", "our", "not", "no", "yes", "if", "then", "else", "when",
    "what", "which", "who", "how", "why", "can", "as", "so", "than", "too",
    "very", "just", "all", "any", "some", "into", "out", "up", "down", "about",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{1,40}")


def redact_secrets(text: str) -> str:
    if not text:
        return ""
    out = text
    for pattern, repl in SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def tokenize(text: str) -> list[str]:
    tokens = TOKEN_RE.findall(text.lower())
    return [t for t in tokens if len(t) >= 2 and t not in STOPWORDS]


def parse_timestamp_ms(val: Any) -> int:
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        num = float(val)
        if num <= 0:
            return 0
        # Heuristic: seconds vs milliseconds
        return int(num * 1000) if num < 10_000_000_000 else int(num)
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return 0
        if s.isdigit():
            return parse_timestamp_ms(int(s))
        try:
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            dt = datetime.fromisoformat(s)
            return int(dt.timestamp() * 1000)
        except ValueError:
            return 0
    return 0


def parse_period(period: str | None) -> tuple[int, int]:
    """Return (from_ms, to_ms) in local epoch milliseconds."""
    now = datetime.now().astimezone()
    now_ms = int(now.timestamp() * 1000)
    if not period or period.strip().lower() in ("all", "any"):
        return 0, now_ms

    p = period.strip().lower()
    if p == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return int(start.timestamp() * 1000), now_ms
    if p == "yesterday":
        yest = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        yest_end = yest.replace(hour=23, minute=59, second=59, microsecond=999000)
        return int(yest.timestamp() * 1000), int(yest_end.timestamp() * 1000)

    # Relative patterns: "1 hour ago", "30 minutes ago", "2h", "7d"
    m = re.fullmatch(r"(\d+)\s*(m|min|minute|minutes|h|hr|hour|hours|d|day|days)(?:\s+ago)?", p)
    if m:
        qty = int(m.group(1))
        unit = m.group(2)[0]
        delta = (
            timedelta(minutes=qty)
            if unit == "m"
            else timedelta(hours=qty)
            if unit == "h"
            else timedelta(days=qty)
        )
        return int((now - delta).timestamp() * 1000), now_ms

    if ".." in period:
        left, right = period.split("..", 1)
        return parse_timestamp_ms(left), parse_timestamp_ms(right) or now_ms

    ts = parse_timestamp_ms(period)
    if ts > 0:
        return ts, now_ms
    return 0, now_ms


def format_iso(ms: int) -> str:
    if not ms:
        return ""
    return datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="seconds")


def extract_blocks_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                t = item.get("text") or item.get("content") or ""
                if isinstance(t, str) and t.strip():
                    parts.append(t.strip())
        return "\n".join(parts).strip()
    if isinstance(content, dict):
        return extract_blocks_text(content.get("blocks") or content.get("content") or content.get("text") or "")
    return ""


def derive_title(turns: list[dict[str, Any]], fallback: str) -> str:
    for turn in turns:
        if turn.get("role") == "user":
            line = next((ln.strip() for ln in turn.get("text", "").splitlines() if ln.strip()), "")
            if line:
                return line[:110] + ("..." if len(line) > 110 else "")
    return fallback


def read_jsonl(path: Path, max_lines: int = 4000) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for idx, line in enumerate(f):
                if idx >= max_lines:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except json.JSONDecodeError:
                    continue
    except OSError:
        return []
    return rows


def collect_orca_sessions() -> list[dict[str, Any]]:
    db_path = Path.home() / ".config" / "orca" / "agent-session-domain.db"
    if not db_path.exists():
        return []
    sessions: list[dict[str, Any]] = []
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
    except sqlite3.Error:
        return []

    try:
        records = conn.execute("SELECT session_id, record_json, adopted_native_id FROM agent_session_records").fetchall()
        for rec in records:
            sid = str(rec["session_id"])
            try:
                meta = json.loads(rec["record_json"])
            except json.JSONDecodeError:
                continue
            provider = str(meta.get("provider") or "orca")
            title = str(meta.get("title") or "").strip()
            cwd = str(meta.get("cwd") or meta.get("workspacePath") or "").strip()
            created_ms = parse_timestamp_ms(meta.get("createdAt"))
            updated_ms = parse_timestamp_ms(meta.get("updatedAt")) or created_ms

            item_rows = conn.execute(
                """
                SELECT message_role, payload_json, turn_completed_at
                FROM journal_items
                WHERE session_id = ? AND hidden = 0 AND kind = 'message'
                  AND message_role IN ('user', 'assistant')
                ORDER BY sequence ASC, sequence_index ASC, ordinal ASC
                LIMIT 600
                """,
                (sid,),
            ).fetchall()

            turns: list[dict[str, Any]] = []
            for row in item_rows:
                role = str(row["message_role"] or "user")
                try:
                    payload = json.loads(row["payload_json"])
                except json.JSONDecodeError:
                    continue
                body = payload.get("body") if isinstance(payload, dict) else None
                text = extract_blocks_text(body if isinstance(body, dict) else payload)
                if not text:
                    continue
                ts_ms = parse_timestamp_ms(payload.get("observedAt") or row["turn_completed_at"]) or updated_ms
                if ts_ms > updated_ms:
                    updated_ms = ts_ms
                if not created_ms or (ts_ms and ts_ms < created_ms):
                    created_ms = ts_ms
                turns.append({"role": role, "text": redact_secrets(text[:12000]), "ts_ms": ts_ms})

            if not turns:
                continue
            sessions.append(
                {
                    "uid": f"orca:{sid}",
                    "agent": provider,
                    "source_kind": "orca",
                    "source_path": f"{db_path}#{sid}",
                    "title": redact_secrets(title or derive_title(turns, sid[:12])),
                    "cwd": cwd,
                    "created_at_ms": created_ms or updated_ms,
                    "updated_at_ms": updated_ms or created_ms,
                    "turns": turns,
                }
            )
    except sqlite3.Error:
        pass
    finally:
        conn.close()
    return sessions


def collect_codex_sessions() -> list[dict[str, Any]]:
    root = Path.home() / ".codex" / "sessions"
    if not root.exists():
        return []
    sessions: list[dict[str, Any]] = []
    for path in root.rglob("*.jsonl"):
        rows = read_jsonl(path)
        if not rows:
            continue
        sid = path.stem
        cwd = ""
        created_ms = 0
        updated_ms = int(path.stat().st_mtime * 1000)
        turns: list[dict[str, Any]] = []
        for row in rows:
            ts = parse_timestamp_ms(row.get("timestamp"))
            if ts and (not created_ms or ts < created_ms):
                created_ms = ts
            if ts and ts > updated_ms:
                updated_ms = ts
            rtype = row.get("type")
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            if rtype == "session_meta":
                sid = str(payload.get("id") or sid)
                cwd = str(payload.get("cwd") or cwd)
            elif rtype == "response_item" and payload.get("type") == "message":
                role = str(payload.get("role") or "")
                if role in ("user", "assistant"):
                    txt = extract_blocks_text(payload.get("content"))
                    if txt:
                        turns.append({"role": role, "text": redact_secrets(txt[:12000]), "ts_ms": ts or updated_ms})
            elif rtype == "event_msg" and payload.get("type") in ("user_message", "agent_message"):
                role = "user" if payload.get("type") == "user_message" else "assistant"
                txt = str(payload.get("message") or "").strip()
                if txt:
                    turns.append({"role": role, "text": redact_secrets(txt[:12000]), "ts_ms": ts or updated_ms})
        if not turns:
            continue
        sessions.append(
            {
                "uid": f"codex:{sid}",
                "agent": "codex",
                "source_kind": "native",
                "source_path": str(path),
                "title": redact_secrets(derive_title(turns, sid[:12])),
                "cwd": cwd,
                "created_at_ms": created_ms or updated_ms,
                "updated_at_ms": updated_ms,
                "turns": turns,
            }
        )
    return sessions


def collect_claude_sessions() -> list[dict[str, Any]]:
    root = Path.home() / ".claude" / "projects"
    if not root.exists():
        return []
    sessions: list[dict[str, Any]] = []
    for path in root.rglob("*.jsonl"):
        rows = read_jsonl(path)
        if not rows:
            continue
        sid = path.stem
        cwd = ""
        created_ms = 0
        updated_ms = int(path.stat().st_mtime * 1000)
        turns: list[dict[str, Any]] = []
        for row in rows:
            ts = parse_timestamp_ms(row.get("timestamp"))
            if ts and (not created_ms or ts < created_ms):
                created_ms = ts
            if ts and ts > updated_ms:
                updated_ms = ts
            if not cwd and isinstance(row.get("cwd"), str):
                cwd = row["cwd"]
            msg = row.get("message")
            if isinstance(msg, dict):
                role = str(msg.get("role") or row.get("type") or "")
                if role in ("user", "assistant"):
                    txt = extract_blocks_text(msg.get("content"))
                    if txt:
                        turns.append({"role": role, "text": redact_secrets(txt[:12000]), "ts_ms": ts or updated_ms})
        if not turns:
            continue
        sessions.append(
            {
                "uid": f"claude:{sid}",
                "agent": "claude",
                "source_kind": "native",
                "source_path": str(path),
                "title": redact_secrets(derive_title(turns, sid[:12])),
                "cwd": cwd,
                "created_at_ms": created_ms or updated_ms,
                "updated_at_ms": updated_ms,
                "turns": turns,
            }
        )
    return sessions


def collect_pi_omp_sessions() -> list[dict[str, Any]]:
    sessions: list[dict[str, Any]] = []
    roots = [
        ("omp", Path.home() / ".omp" / "agent" / "sessions"),
        ("pi", Path.home() / ".pi" / "agent" / "sessions"),
    ]
    for agent, root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*.jsonl"):
            if path.name == "changes.jsonl":
                continue
            rows = read_jsonl(path)
            if not rows:
                continue
            sid = path.stem
            cwd = ""
            title = ""
            created_ms = 0
            updated_ms = int(path.stat().st_mtime * 1000)
            turns: list[dict[str, Any]] = []
            for row in rows:
                ts = parse_timestamp_ms(row.get("timestamp"))
                if ts and (not created_ms or ts < created_ms):
                    created_ms = ts
                if ts and ts > updated_ms:
                    updated_ms = ts
                rtype = row.get("type")
                if rtype == "session":
                    sid = str(row.get("id") or sid)
                    cwd = str(row.get("cwd") or cwd)
                elif rtype == "session_info" and isinstance(row.get("name"), str):
                    title = row["name"].strip()
                elif rtype == "message" and isinstance(row.get("message"), dict):
                    msg = row["message"]
                    role = str(msg.get("role") or "")
                    if role in ("user", "assistant"):
                        txt = extract_blocks_text(msg.get("content"))
                        if txt:
                            turns.append({"role": role, "text": redact_secrets(txt[:12000]), "ts_ms": ts or updated_ms})
            if not turns:
                continue
            sessions.append(
                {
                    "uid": f"{agent}:{sid}",
                    "agent": agent,
                    "source_kind": "native",
                    "source_path": str(path),
                    "title": redact_secrets(title or derive_title(turns, sid[:12])),
                    "cwd": cwd,
                    "created_at_ms": created_ms or updated_ms,
                    "updated_at_ms": updated_ms,
                    "turns": turns,
                }
            )
    return sessions


def collect_agy_transcripts() -> list[dict[str, Any]]:
    brain_root = Path.home() / ".gemini" / "antigravity-cli" / "brain"
    if not brain_root.exists():
        return []
    sessions: list[dict[str, Any]] = []
    for conv_dir in brain_root.iterdir():
        if not conv_dir.is_dir():
            continue
        transcript = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
        if not transcript.exists():
            continue
        rows = read_jsonl(transcript)
        if not rows:
            continue
        sid = conv_dir.name
        updated_ms = int(transcript.stat().st_mtime * 1000)
        created_ms = updated_ms
        turns: list[dict[str, Any]] = []
        for row in rows:
            role = str(row.get("role") or row.get("author") or "")
            if role in ("user", "model", "assistant"):
                norm_role = "assistant" if role == "model" else role
                txt = extract_blocks_text(row.get("content") or row.get("text") or row.get("parts") or "")
                ts = parse_timestamp_ms(row.get("timestamp") or row.get("ts")) or updated_ms
                if ts < created_ms:
                    created_ms = ts
                if txt:
                    turns.append({"role": norm_role, "text": redact_secrets(txt[:12000]), "ts_ms": ts})
        if not turns:
            continue
        sessions.append(
            {
                "uid": f"agy:{sid}",
                "agent": "antigravity",
                "source_kind": "native",
                "source_path": str(transcript),
                "title": redact_secrets(derive_title(turns, sid[:12])),
                "cwd": "",
                "created_at_ms": created_ms,
                "updated_at_ms": updated_ms,
                "turns": turns,
            }
        )
    return sessions


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            uid TEXT PRIMARY KEY,
            agent TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            source_path TEXT NOT NULL,
            title TEXT NOT NULL,
            cwd TEXT NOT NULL,
            created_at_ms INTEGER NOT NULL,
            updated_at_ms INTEGER NOT NULL,
            turn_count INTEGER NOT NULL,
            turns_json TEXT NOT NULL,
            tfidf_json TEXT NOT NULL,
            content_hash TEXT NOT NULL
        );
        """
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS sessions_fts USING fts5(
            uid UNINDEXED,
            title,
            cwd,
            agent,
            body_text,
            tokenize='porter unicode61'
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def rebuild_tfidf(conn: sqlite3.Connection) -> None:
    rows = conn.execute("SELECT uid, title, cwd, turns_json FROM sessions").fetchall()
    total_docs = len(rows)
    if total_docs == 0:
        conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('idf_json', '{}')")
        conn.commit()
        return

    doc_tfs: dict[str, Counter[str]] = {}
    df: Counter[str] = Counter()
    for r in rows:
        uid = r["uid"]
        turns = json.loads(r["turns_json"])
        text = f"{r['title']} {r['cwd']} " + " ".join(t.get("text", "")[:2000] for t in turns)
        toks = tokenize(text)
        tf = Counter(toks)
        doc_tfs[uid] = tf
        for term in tf.keys():
            df[term] += 1

    idf = {term: math.log((total_docs + 1) / (freq + 1)) + 1.0 for term, freq in df.items() if freq >= 1}
    # Keep compact vocabulary for fast query-time cosine
    for uid, tf in doc_tfs.items():
        if not tf:
            vec: dict[str, float] = {}
        else:
            max_tf = max(tf.values())
            scored = {
                term: (0.5 + 0.5 * (cnt / max_tf)) * idf.get(term, 1.0)
                for term, cnt in tf.items()
            }
            top_terms = sorted(scored.items(), key=lambda kv: kv[1], reverse=True)[:120]
            norm = math.sqrt(sum(v * v for _, v in top_terms)) or 1.0
            vec = {k: round(v / norm, 5) for k, v in top_terms}
        conn.execute("UPDATE sessions SET tfidf_json = ? WHERE uid = ?", (json.dumps(vec), uid))

    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('idf_json', ?)", (json.dumps(idf),))
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('last_ingest_ms', ?)", (str(int(time.time() * 1000)),))
    conn.commit()


def run_ingest(db_path: Path) -> dict[str, Any]:
    conn = init_db(db_path)
    collected: list[dict[str, Any]] = []
    for collector in (
        collect_orca_sessions,
        collect_codex_sessions,
        collect_claude_sessions,
        collect_pi_omp_sessions,
        collect_agy_transcripts,
    ):
        collected.extend(collector())

    # Deduplicate by uid, preferring the newest updated_at_ms
    by_uid: dict[str, dict[str, Any]] = {}
    for item in collected:
        prev = by_uid.get(item["uid"])
        if not prev or item["updated_at_ms"] >= prev["updated_at_ms"]:
            by_uid[item["uid"]] = item

    upserted = 0
    skipped = 0
    for uid, s in by_uid.items():
        turns_json = json.dumps(s["turns"], ensure_ascii=False)
        body_text = "\n".join(f"{t['role']}: {t['text']}" for t in s["turns"])
        chash = hashlib.sha256(f"{s['title']}|{s['updated_at_ms']}|{len(s['turns'])}".encode()).hexdigest()[:16]
        existing = conn.execute("SELECT content_hash FROM sessions WHERE uid = ?", (uid,)).fetchone()
        if existing and existing["content_hash"] == chash:
            skipped += 1
            continue

        conn.execute(
            """
            INSERT INTO sessions (uid, agent, source_kind, source_path, title, cwd, created_at_ms, updated_at_ms, turn_count, turns_json, tfidf_json, content_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?)
            ON CONFLICT(uid) DO UPDATE SET
                agent=excluded.agent,
                source_kind=excluded.source_kind,
                source_path=excluded.source_path,
                title=excluded.title,
                cwd=excluded.cwd,
                created_at_ms=excluded.created_at_ms,
                updated_at_ms=excluded.updated_at_ms,
                turn_count=excluded.turn_count,
                turns_json=excluded.turns_json,
                content_hash=excluded.content_hash
            """,
            (
                uid,
                s["agent"],
                s["source_kind"],
                s["source_path"],
                s["title"],
                s["cwd"],
                s["created_at_ms"],
                s["updated_at_ms"],
                len(s["turns"]),
                turns_json,
                chash,
            ),
        )
        conn.execute("DELETE FROM sessions_fts WHERE uid = ?", (uid,))
        conn.execute(
            "INSERT INTO sessions_fts (uid, title, cwd, agent, body_text) VALUES (?, ?, ?, ?, ?)",
            (uid, s["title"], s["cwd"], s["agent"], body_text[:200000]),
        )
        upserted += 1

    conn.commit()
    if upserted > 0:
        rebuild_tfidf(conn)
    total = conn.execute("SELECT count(*) AS c FROM sessions").fetchone()["c"]
    conn.close()
    return {"total": total, "upserted": upserted, "skipped": skipped, "db_path": str(db_path)}


def list_sessions(
    db_path: Path,
    period: str | None = None,
    agent: str | None = None,
    limit: int = 40,
) -> list[dict[str, Any]]:
    conn = init_db(db_path)
    from_ms, to_ms = parse_period(period)
    sql = "SELECT uid, agent, source_kind, source_path, title, cwd, created_at_ms, updated_at_ms, turn_count FROM sessions WHERE updated_at_ms >= ? AND updated_at_ms <= ?"
    params: list[Any] = [from_ms, to_ms]
    if agent and agent.lower() != "all":
        sql += " AND lower(agent) = ?"
        params.append(agent.lower())
    sql += " ORDER BY updated_at_ms DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [
        {
            "uid": r["uid"],
            "agent": r["agent"],
            "source_kind": r["source_kind"],
            "source_path": r["source_path"],
            "title": r["title"],
            "cwd": r["cwd"],
            "created_at": format_iso(r["created_at_ms"]),
            "updated_at": format_iso(r["updated_at_ms"]),
            "turn_count": r["turn_count"],
        }
        for r in rows
    ]


def search_sessions(
    db_path: Path,
    query: str,
    period: str | None = None,
    agent: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    q = query.strip()
    if not q:
        return list_sessions(db_path, period=period, agent=agent, limit=limit)

    conn = init_db(db_path)
    from_ms, to_ms = parse_period(period)
    idf_row = conn.execute("SELECT value FROM meta WHERE key = 'idf_json'").fetchone()
    idf: dict[str, float] = json.loads(idf_row["value"]) if idf_row else {}

    # 1. Query TF-IDF vector
    q_tokens = tokenize(q)
    q_tf = Counter(q_tokens)
    q_vec: dict[str, float] = {}
    if q_tf:
        q_raw = {t: (1.0 + math.log(c)) * idf.get(t, 1.0) for t, c in q_tf.items()}
        q_norm = math.sqrt(sum(v * v for v in q_raw.values())) or 1.0
        q_vec = {k: v / q_norm for k, v in q_raw.items()}

    # 2. FTS5 BM25 candidates
    fts_terms = " OR ".join(f'"{t}"' for t in q_tokens[:8]) if q_tokens else f'"{q}"'
    bm25_scores: dict[str, float] = {}
    try:
        fts_rows = conn.execute(
            "SELECT uid, bm25(sessions_fts) AS rank FROM sessions_fts WHERE sessions_fts MATCH ? LIMIT 200",
            (fts_terms,),
        ).fetchall()
        for r in fts_rows:
            # SQLite bm25() is negative (closer to -inf is better)
            bm25_scores[r["uid"]] = max(0.0, -float(r["rank"]))
    except sqlite3.OperationalError:
        pass

    max_bm25 = max(bm25_scores.values(), default=1.0) or 1.0

    # 3. Hybrid scoring across period/agent-filtered sessions
    sql = "SELECT uid, agent, source_kind, source_path, title, cwd, created_at_ms, updated_at_ms, turn_count, tfidf_json FROM sessions WHERE updated_at_ms >= ? AND updated_at_ms <= ?"
    params: list[Any] = [from_ms, to_ms]
    if agent and agent.lower() != "all":
        sql += " AND lower(agent) = ?"
        params.append(agent.lower())

    results: list[dict[str, Any]] = []
    for r in conn.execute(sql, params):
        uid = r["uid"]
        norm_bm25 = bm25_scores.get(uid, 0.0) / max_bm25 if uid in bm25_scores else 0.0
        doc_vec: dict[str, float] = json.loads(r["tfidf_json"] or "{}")
        cosine = sum(q_vec[t] * doc_vec[t] for t in q_vec if t in doc_vec) if q_vec and doc_vec else 0.0
        score = round(0.55 * norm_bm25 + 0.45 * cosine, 4)
        if score <= 0.01:
            continue
        results.append(
            {
                "uid": uid,
                "agent": r["agent"],
                "source_kind": r["source_kind"],
                "source_path": r["source_path"],
                "title": r["title"],
                "cwd": r["cwd"],
                "created_at": format_iso(r["created_at_ms"]),
                "updated_at": format_iso(r["updated_at_ms"]),
                "turn_count": r["turn_count"],
                "score": score,
            }
        )

    conn.close()
    results.sort(key=lambda item: (item["score"], item["updated_at"]), reverse=True)
    return results[:limit]


def export_session(db_path: Path, uid: str, period: str | None = None) -> dict[str, Any] | None:
    conn = init_db(db_path)
    row = conn.execute("SELECT * FROM sessions WHERE uid = ?", (uid,)).fetchone()
    conn.close()
    if not row:
        return None
    turns = json.loads(row["turns_json"])
    if period and period.lower() not in ("all", "any"):
        from_ms, to_ms = parse_period(period)
        filtered = [t for t in turns if from_ms <= int(t.get("ts_ms") or 0) <= to_ms]
        if filtered:
            turns = filtered
    return {
        "uid": row["uid"],
        "agent": row["agent"],
        "source_kind": row["source_kind"],
        "source_path": row["source_path"],
        "title": row["title"],
        "cwd": row["cwd"],
        "created_at": format_iso(row["created_at_ms"]),
        "updated_at": format_iso(row["updated_at_ms"]),
        "turn_count": len(turns),
        "turns": turns,
    }


WEB_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Session Journal Hub</title>
  <style>
    :root {
      --bg: #f6f5f0;
      --panel: #ffffff;
      --panel-alt: #efede6;
      --ink: #18181b;
      --muted: #52525b;
      --line: #d6d3c9;
      --accent: #0f766e;
      --accent-ink: #ffffff;
      --user-bg: #eef5f4;
    }
    [data-theme="dark"] {
      --bg: #121316;
      --panel: #1a1c20;
      --panel-alt: #22252b;
      --ink: #f4f4f5;
      --muted: #a1a1aa;
      --line: #2e323a;
      --accent: #2dd4bf;
      --accent-ink: #0f172a;
      --user-bg: #172726;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.5;
    }
    header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 20px;
      background: var(--panel);
      border-bottom: 1px solid var(--line);
    }
    header h1 {
      margin: 0;
      font-size: 16px;
      font-weight: 650;
      letter-spacing: -0.01em;
    }
    .toolbar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }
    input, select, button {
      font: inherit;
      font-size: 13px;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 7px 10px;
      background: var(--panel);
      color: var(--ink);
    }
    input[type="search"] { min-width: 260px; }
    button { cursor: pointer; font-weight: 500; }
    button.primary {
      background: var(--accent);
      color: var(--accent-ink);
      border-color: var(--accent);
    }
    button:disabled { opacity: 0.6; cursor: wait; }
    main {
      display: grid;
      grid-template-columns: 360px 1fr;
      height: calc(100vh - 63px);
    }
    @media (max-width: 860px) {
      main { grid-template-columns: 1fr; height: auto; }
    }
    .list-pane {
      border-right: 1px solid var(--line);
      overflow-y: auto;
      background: var(--panel);
    }
    .session-item {
      display: block;
      width: 100%;
      text-align: left;
      border: 0;
      border-bottom: 1px solid var(--line);
      border-radius: 0;
      padding: 12px 16px;
      background: transparent;
      color: var(--ink);
    }
    .session-item:hover { background: var(--panel-alt); }
    .session-item.active {
      background: var(--panel-alt);
      box-shadow: inset 3px 0 0 var(--accent);
    }
    .session-title {
      font-size: 13.5px;
      font-weight: 600;
      margin-bottom: 4px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .session-meta {
      font-size: 12px;
      color: var(--muted);
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }
    .detail-pane {
      overflow-y: auto;
      padding: 20px 24px;
    }
    .detail-head {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
      padding-bottom: 14px;
      border-bottom: 1px solid var(--line);
      margin-bottom: 16px;
    }
    .detail-head h2 { margin: 0 0 6px 0; font-size: 18px; }
    .detail-actions { display: flex; gap: 8px; flex-wrap: wrap; }
    .turn {
      margin-bottom: 12px;
      padding: 12px 14px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--panel);
      white-space: pre-wrap;
      word-break: break-word;
      font-size: 13.5px;
    }
    .turn.user { background: var(--user-bg); }
    .turn-role {
      font-size: 11.5px;
      font-weight: 600;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 6px;
    }
    .empty {
      color: var(--muted);
      padding: 28px 20px;
      font-size: 14px;
    }
    .status-line {
      font-size: 12px;
      color: var(--muted);
      padding: 8px 16px;
      border-bottom: 1px solid var(--line);
      background: var(--panel-alt);
    }
  </style>
</head>
<body>
  <header>
    <h1>Session Journal Hub</h1>
    <div class="toolbar">
      <input id="q" type="search" placeholder="Search sessions (press /)" aria-label="Search sessions" />
      <select id="agent" aria-label="Filter by agent">
        <option value="all">All agents</option>
        <option value="antigravity">Antigravity</option>
        <option value="codex">Codex</option>
        <option value="claude">Claude</option>
        <option value="omp">OMP</option>
        <option value="pi">Pi</option>
      </select>
      <select id="period" aria-label="Filter by period">
        <option value="all">All time</option>
        <option value="today">Today (00:00 - now)</option>
        <option value="1 hour ago">Last 1 hour</option>
        <option value="24 hours ago">Last 24 hours</option>
        <option value="7 days ago">Last 7 days</option>
      </select>
      <button id="ingestBtn" class="primary" type="button">Ingest sessions</button>
      <button id="themeBtn" type="button">Dark mode</button>
    </div>
  </header>
  <main>
    <section class="list-pane" aria-label="Session list">
      <div id="statusLine" class="status-line">Loading sessions...</div>
      <div id="sessionList"></div>
    </section>
    <section id="detailPane" class="detail-pane" aria-label="Session transcript">
      <div class="empty">Select a session from the list to read its redacted transcript or copy OKF source metadata.</div>
    </section>
  </main>
  <script>
    const qEl = document.getElementById('q');
    const agentEl = document.getElementById('agent');
    const periodEl = document.getElementById('period');
    const listEl = document.getElementById('sessionList');
    const detailEl = document.getElementById('detailPane');
    const statusEl = document.getElementById('statusLine');
    const ingestBtn = document.getElementById('ingestBtn');
    const themeBtn = document.getElementById('themeBtn');

    let currentItems = [];
    let selectedUid = null;
    let currentDetail = null;

    function esc(str) {
      return String(str || '').replace(/[&<>"']/g, ch => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
      }[ch]));
    }

    themeBtn.addEventListener('click', () => {
      const dark = document.documentElement.getAttribute('data-theme') === 'dark';
      document.documentElement.setAttribute('data-theme', dark ? 'light' : 'dark');
      themeBtn.textContent = dark ? 'Dark mode' : 'Light mode';
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === '/' && document.activeElement !== qEl) {
        e.preventDefault();
        qEl.focus();
      }
    });

    async function loadSessions() {
      const params = new URLSearchParams({
        q: qEl.value.trim(),
        agent: agentEl.value,
        period: periodEl.value,
        limit: '50',
      });
      const res = await fetch('/api/search?' + params.toString());
      const data = await res.json();
      currentItems = data.items || [];
      statusEl.textContent = currentItems.length + ' session(s) matched';
      renderList();
    }

    function renderList() {
      if (!currentItems.length) {
        listEl.innerHTML = '<div class="empty">No matching sessions. Adjust filters or run Ingest sessions.</div>';
        return;
      }
      listEl.innerHTML = currentItems.map(item => `
        <button class="session-item ${item.uid === selectedUid ? 'active' : ''}" data-uid="${esc(item.uid)}" type="button">
          <div class="session-title">${esc(item.title)}</div>
          <div class="session-meta">
            <span>${esc(item.agent)}</span>
            <span>${esc(item.turn_count)} turns</span>
            ${item.score !== undefined ? `<span>score ${esc(item.score)}</span>` : ''}
            <span>${esc((item.updated_at || '').slice(0, 16).replace('T', ' '))}</span>
          </div>
        </button>
      `).join('');
      listEl.querySelectorAll('.session-item').forEach(btn => {
        btn.addEventListener('click', () => selectSession(btn.dataset.uid));
      });
    }

    async function selectSession(uid) {
      selectedUid = uid;
      renderList();
      detailEl.innerHTML = '<div class="empty">Loading transcript...</div>';
      const res = await fetch('/api/session?uid=' + encodeURIComponent(uid));
      if (!res.ok) {
        detailEl.innerHTML = '<div class="empty">Failed to load session transcript.</div>';
        return;
      }
      currentDetail = await res.json();
      renderDetail(currentDetail);
    }

    function renderDetail(s) {
      const turnsHtml = (s.turns || []).map(t => `
        <article class="turn ${t.role === 'user' ? 'user' : 'assistant'}">
          <div class="turn-role">${esc(t.role)}</div>
          <div>${esc(t.text)}</div>
        </article>
      `).join('');
      detailEl.innerHTML = `
        <div class="detail-head">
          <div>
            <h2>${esc(s.title)}</h2>
            <div class="session-meta">
              <span>Agent: ${esc(s.agent)}</span>
              <span>Source: ${esc(s.source_path)}</span>
              ${s.cwd ? `<span>CWD: ${esc(s.cwd)}</span>` : ''}
            </div>
          </div>
          <div class="detail-actions">
            <button id="copyOkfBtn" type="button">Copy OKF Source</button>
            <button id="copyMdBtn" type="button">Copy Transcript</button>
          </div>
        </div>
        ${turnsHtml || '<div class="empty">No visible turns recorded.</div>'}
      `;
      document.getElementById('copyOkfBtn').addEventListener('click', () => {
        const yaml = [
          '  - id: "' + s.uid.replace(/[^a-zA-Z0-9_-]/g, '-') + '"',
          '    resource: "' + s.source_path + '"',
          '    title: "' + s.title.replace(/"/g, '\\"') + '"',
          '    author: "' + s.agent + '"',
          '    usage_count: ' + s.turn_count,
        ].join('\\n');
        navigator.clipboard.writeText(yaml);
      });
      document.getElementById('copyMdBtn').addEventListener('click', () => {
        const md = '# ' + s.title + '\\n\\n' + (s.turns || []).map(t => '### ' + t.role + '\\n\\n' + t.text).join('\\n\\n');
        navigator.clipboard.writeText(md);
      });
    }

    ingestBtn.addEventListener('click', async () => {
      ingestBtn.disabled = true;
      ingestBtn.textContent = 'Ingesting...';
      try {
        const res = await fetch('/api/ingest', { method: 'POST' });
        const stats = await res.json();
        statusEl.textContent = 'Indexed ' + stats.total + ' sessions (' + stats.upserted + ' updated)';
        await loadSessions();
      } finally {
        ingestBtn.disabled = false;
        ingestBtn.textContent = 'Ingest sessions';
      }
    });

    let timer = null;
    qEl.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(loadSessions, 180);
    });
    agentEl.addEventListener('change', loadSessions);
    periodEl.addEventListener('change', loadSessions);
    loadSessions();
  </script>
</body>
</html>
"""


def make_handler(db_path: Path):
    class HubHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, payload: Any, status: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path == "/":
                raw = WEB_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if parsed.path == "/api/search":
                q = (qs.get("q") or [""])[0]
                agent = (qs.get("agent") or ["all"])[0]
                period = (qs.get("period") or ["all"])[0]
                limit = int((qs.get("limit") or ["40"])[0])
                items = search_sessions(db_path, q, period=period, agent=agent, limit=limit)
                self._send_json({"items": items})
                return
            if parsed.path == "/api/session":
                uid = (qs.get("uid") or [""])[0]
                data = export_session(db_path, uid)
                if not data:
                    self._send_json({"error": "Session not found"}, status=404)
                    return
                self._send_json(data)
                return
            self._send_json({"error": "Not found"}, status=404)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/ingest":
                stats = run_ingest(db_path)
                self._send_json(stats)
                return
            self._send_json({"error": "Not found"}, status=404)

    return HubHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Zero-dependency agent session history hub")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="SQLite index path")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ingest = sub.add_parser("ingest", help="Ingest Orca + native agent sessions into SQLite FTS5 + TF-IDF")
    p_ingest.add_argument("--json", action="store_true")

    p_list = sub.add_parser("list", help="List sessions filtered by period/agent")
    p_list.add_argument("--period", default="today")
    p_list.add_argument("--agent", default="all")
    p_list.add_argument("--limit", type=int, default=30)
    p_list.add_argument("--json", action="store_true")

    p_search = sub.add_parser("search", help="Hybrid FTS5 BM25 + TF-IDF cosine search")
    p_search.add_argument("query")
    p_search.add_argument("--period", default="all")
    p_search.add_argument("--agent", default="all")
    p_search.add_argument("--limit", type=int, default=20)
    p_search.add_argument("--json", action="store_true")

    p_export = sub.add_parser("export", help="Export redacted session transcript")
    p_export.add_argument("uid")
    p_export.add_argument("--period", default="all")
    p_export.add_argument("--json", action="store_true")

    p_serve = sub.add_parser("serve", help="Start browser webapp")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--open", action="store_true")

    args = parser.parse_args()
    db_path: Path = args.db

    if args.cmd == "ingest":
        res = run_ingest(db_path)
        print(json.dumps(res, indent=2) if args.json else f"Indexed {res['total']} sessions ({res['upserted']} updated, {res['skipped']} unchanged)")
        return 0

    if args.cmd == "list":
        if not db_path.exists():
            run_ingest(db_path)
        items = list_sessions(db_path, period=args.period, agent=args.agent, limit=args.limit)
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
        else:
            for it in items:
                print(f"{it['uid']} | {it['agent']} | {it['updated_at']} | {it['title']}")
        return 0

    if args.cmd == "search":
        if not db_path.exists():
            run_ingest(db_path)
        items = search_sessions(db_path, args.query, period=args.period, agent=args.agent, limit=args.limit)
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
        else:
            for it in items:
                print(f"[{it.get('score', 0):.3f}] {it['uid']} | {it['agent']} | {it['title']}")
        return 0

    if args.cmd == "export":
        data = export_session(db_path, args.uid, period=args.period)
        if not data:
            print(f"Session not found: {args.uid}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            print(f"# {data['title']}\nAgent: {data['agent']}\nSource: {data['source_path']}\n")
            for t in data["turns"]:
                print(f"## {t['role']}\n{t['text']}\n")
        return 0

    if args.cmd == "serve":
        if not db_path.exists():
            run_ingest(db_path)
        url = f"http://{args.host}:{args.port}"
        server = ThreadingHTTPServer((args.host, args.port), make_handler(db_path))
        print(f"Session Journal Hub listening on {url}")
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.shutdown()
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
