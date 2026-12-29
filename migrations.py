"""Versioned, additive, repeatable SQLite migrations with a verified backup.

Rollback: stop the server, then `python -m migrations restore <db> <db>.pre-v<N>.bak`.
"""
from __future__ import annotations

import glob
import os
import sqlite3
import sys
import time

V1_IDENTITY = """
CREATE TABLE IF NOT EXISTS web_sessions (
    digest TEXT PRIMARY KEY, user_id INTEGER NOT NULL, csrf TEXT NOT NULL,
    issued_at REAL NOT NULL, expires_at REAL NOT NULL, revoked_at REAL);
CREATE TABLE IF NOT EXISTS pending_consents (
    digest TEXT PRIMARY KEY, kind TEXT NOT NULL, browser TEXT NOT NULL, user_id INTEGER NOT NULL DEFAULT 0,
    payload_json TEXT NOT NULL, csrf TEXT NOT NULL, expires_at REAL NOT NULL, used_at REAL);
CREATE TABLE IF NOT EXISTS auth_codes (
    digest TEXT PRIMARY KEY, payload_json TEXT NOT NULL, expires_at REAL NOT NULL, used_at REAL);
CREATE TABLE IF NOT EXISTS agent_grants (
    id TEXT PRIMARY KEY, owner_key TEXT NOT NULL, user_id INTEGER NOT NULL, client_id TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL, scopes_json TEXT NOT NULL, resources_json TEXT NOT NULL, audience TEXT NOT NULL,
    issued_at REAL NOT NULL, expires_at REAL NOT NULL, revoked_at REAL, last_used_at REAL);
CREATE INDEX IF NOT EXISTS idx_grants_owner ON agent_grants(owner_key);
CREATE TABLE IF NOT EXISTS grant_tokens (
    digest TEXT PRIMARY KEY, grant_id TEXT NOT NULL, kind TEXT NOT NULL,
    expires_at REAL NOT NULL, used_at REAL);
CREATE INDEX IF NOT EXISTS idx_grant_tokens_grant ON grant_tokens(grant_id);
CREATE TABLE IF NOT EXISTS pairings (
    device_digest TEXT PRIMARY KEY, user_code TEXT UNIQUE NOT NULL, agent_name TEXT NOT NULL,
    scopes_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', grant_id TEXT NOT NULL DEFAULT '',
    interval_s INTEGER NOT NULL DEFAULT 5, last_poll REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS rate_events (bucket TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_rate_events ON rate_events(bucket, at);
"""

NOTE_COLUMNS = {
    "kind": "TEXT NOT NULL DEFAULT 'note'",
    "anchor_state": "TEXT NOT NULL DEFAULT 'legacy'",
    "anchor_v": "INTEGER NOT NULL DEFAULT 0",
    "page_fp": "TEXT NOT NULL DEFAULT ''",
    "bbox_json": "TEXT NOT NULL DEFAULT ''",
    "rects_json": "TEXT NOT NULL DEFAULT ''",
    "first_rect_json": "TEXT NOT NULL DEFAULT ''",
    "geometry_json": "TEXT NOT NULL DEFAULT ''",
    "actor_kind": "TEXT NOT NULL DEFAULT 'legacy'",
    "actor_id": "TEXT NOT NULL DEFAULT ''",
    "actor_label": "TEXT NOT NULL DEFAULT ''",
    "review": "TEXT NOT NULL DEFAULT 'unreviewed'",
    "parent_id": "TEXT NOT NULL DEFAULT ''",
    "group_id": "TEXT NOT NULL DEFAULT ''",
    "purpose": "TEXT NOT NULL DEFAULT ''",
    "reason": "TEXT NOT NULL DEFAULT ''",
    "rev": "INTEGER NOT NULL DEFAULT 1",
    "deleted_at": "REAL",
}

V2_ANCHORS_SYNC = """
CREATE INDEX IF NOT EXISTS idx_notes_position ON anchored_notes(owner_key, doc_id, page_num, start_idx, id);
CREATE INDEX IF NOT EXISTS idx_notes_actor ON anchored_notes(owner_key, doc_id, actor_kind, deleted_at);
CREATE TABLE IF NOT EXISTS doc_layer_prefs (
    owner_key TEXT NOT NULL, doc_id TEXT NOT NULL, layer_id TEXT NOT NULL,
    visible INTEGER NOT NULL DEFAULT 1, opacity REAL NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (owner_key, doc_id, layer_id));
CREATE TABLE IF NOT EXISTS mutations (
    owner_key TEXT NOT NULL, actor_id TEXT NOT NULL, request_id TEXT NOT NULL, op TEXT NOT NULL,
    payload_digest TEXT NOT NULL, result_json TEXT NOT NULL, expires_at REAL NOT NULL,
    PRIMARY KEY (owner_key, actor_id, request_id));
CREATE TABLE IF NOT EXISTS owner_changes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, owner_key TEXT NOT NULL, kind TEXT NOT NULL,
    object_id TEXT NOT NULL, doc_id TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1,
    action TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_changes_owner ON owner_changes(owner_key, seq);
"""

V3_MNJM = """
CREATE TABLE IF NOT EXISTS annotation_reviews (
    owner_key TEXT NOT NULL, note_id TEXT NOT NULL, action TEXT NOT NULL, at REAL NOT NULL,
    user_id INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS kg_aliases (
    owner_key TEXT NOT NULL, space_id TEXT NOT NULL DEFAULT '', entity_type TEXT NOT NULL,
    alias_key TEXT NOT NULL, entity_id TEXT NOT NULL,
    PRIMARY KEY (owner_key, space_id, entity_type, alias_key));
CREATE TABLE IF NOT EXISTS kg_proposals (
    id TEXT PRIMARY KEY, owner_key TEXT NOT NULL, space_id TEXT NOT NULL DEFAULT '',
    target_kind TEXT NOT NULL, target_id TEXT NOT NULL, actor_id TEXT NOT NULL, actor_label TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL, review TEXT NOT NULL DEFAULT 'proposed', rev INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS kg_evidence (
    id TEXT PRIMARY KEY, owner_key TEXT NOT NULL, space_id TEXT NOT NULL DEFAULT '',
    target_kind TEXT NOT NULL, target_id TEXT NOT NULL, doc_id TEXT NOT NULL, page_num INTEGER NOT NULL,
    anchor_json TEXT NOT NULL, actor_id TEXT NOT NULL, actor_label TEXT NOT NULL DEFAULT '',
    proposal_id TEXT NOT NULL DEFAULT '', span_key TEXT NOT NULL, created_at REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS idx_evidence_dedupe
    ON kg_evidence(owner_key, target_kind, target_id, actor_id, span_key);
"""


def _script(conn: sqlite3.Connection, sql: str) -> None:
    for statement in sql.split(";"):
        if statement.strip():
            conn.execute(statement)


def _v2(conn: sqlite3.Connection) -> None:
    have = {r[1] for r in conn.execute("PRAGMA table_info(anchored_notes)")}
    for name, ddl in NOTE_COLUMNS.items():
        if name not in have:
            conn.execute(f"ALTER TABLE anchored_notes ADD COLUMN {name} {ddl}")
    _script(conn, V2_ANCHORS_SYNC)


V4_INK = """
CREATE TABLE IF NOT EXISTS ink_strokes (
    owner_key TEXT NOT NULL, doc_id TEXT NOT NULL, id TEXT NOT NULL, page INTEGER NOT NULL,
    data_json TEXT NOT NULL, deleted_at REAL, updated_at REAL NOT NULL,
    PRIMARY KEY (owner_key, doc_id, id));
"""


# A table of its own: the previous release inserts into agent_grants by position, so a new column would break rollback.
V5_PAUSES = "CREATE TABLE IF NOT EXISTS grant_pauses (grant_id TEXT PRIMARY KEY, paused_at REAL NOT NULL);"


V6_TOGETHER = """
CREATE TABLE IF NOT EXISTS together_books (
    id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL, doc_id TEXT NOT NULL, title TEXT NOT NULL, mode TEXT NOT NULL,
    first_page INTEGER NOT NULL, last_page INTEGER NOT NULL, invite_digest TEXT NOT NULL DEFAULT '',
    invite_role TEXT NOT NULL DEFAULT '', seq INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, closed_at REAL);
CREATE TABLE IF NOT EXISTS together_members (
    id TEXT PRIMARY KEY, book_id TEXT NOT NULL, user_id INTEGER NOT NULL, role TEXT NOT NULL, name TEXT NOT NULL,
    joined_at REAL NOT NULL, removed_at REAL, UNIQUE (book_id, user_id));
CREATE INDEX IF NOT EXISTS idx_together_members_user ON together_members(user_id);
CREATE TABLE IF NOT EXISTS together_notes (
    id TEXT PRIMARY KEY, book_id TEXT NOT NULL, seq INTEGER NOT NULL, page INTEGER NOT NULL, start_idx INTEGER,
    end_idx INTEGER, quote TEXT NOT NULL, text TEXT NOT NULL, parent_id TEXT NOT NULL, actor_kind TEXT NOT NULL,
    actor_id TEXT NOT NULL, actor_name TEXT NOT NULL, with_name TEXT NOT NULL, member_id TEXT NOT NULL,
    created_at REAL NOT NULL, deleted_at REAL);
CREATE INDEX IF NOT EXISTS idx_together_notes ON together_notes(book_id, seq);
CREATE TABLE IF NOT EXISTS together_grants (
    grant_id TEXT NOT NULL, book_id TEXT NOT NULL, PRIMARY KEY (grant_id, book_id));
"""


STEPS = ((1, lambda c: _script(c, V1_IDENTITY)), (2, _v2), (3, lambda c: _script(c, V3_MNJM)),
         (4, lambda c: _script(c, V4_INK)), (5, lambda c: _script(c, V5_PAUSES)),
         (6, lambda c: _script(c, V6_TOGETHER)))


def _copy(source: str, target: str) -> None:
    src, dst = sqlite3.connect(source), sqlite3.connect(target)
    try:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Database copy failed its integrity check")
    finally:
        src.close()
        dst.close()
    os.chmod(target, 0o600)


BACKUP_DAYS = 30


def prune_backups(db_path: str, now: float | None = None) -> list[str]:
    """Pre-migration copies contain user data, so they do not live forever."""
    limit = (time.time() if now is None else now) - BACKUP_DAYS * 86400
    removed = []
    for path in glob.glob(glob.escape(db_path) + ".pre-v*.bak"):
        if os.path.getmtime(path) < limit:
            os.remove(path)
            removed.append(path)
    return removed


def migrate(db_path: str) -> list[int]:
    """Apply pending steps. Returns the versions applied."""
    prune_backups(db_path)
    conn = sqlite3.connect(db_path, timeout=30, isolation_level=None)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at REAL)")
        done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
        pending = [(v, step) for v, step in STEPS if v not in done]
        if not pending:
            return []
        has_data = any(
            conn.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone()
            for t in ("users", "anchored_notes", "spaces")
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone())
        if has_data:
            _copy(db_path, f"{db_path}.pre-v{pending[0][0]}.bak")
        for version, step in pending:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if not conn.execute("SELECT 1 FROM schema_migrations WHERE version=?", (version,)).fetchone():
                    step(conn)
                    conn.execute("INSERT INTO schema_migrations VALUES (?, ?)", (version, time.time()))
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return [v for v, _ in pending]
    finally:
        conn.close()


def restore(db_path: str, backup_path: str) -> None:
    if not os.path.isfile(backup_path):
        raise FileNotFoundError(backup_path)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(db_path + suffix):
            os.remove(db_path + suffix)
    _copy(backup_path, db_path)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "restore":
        restore(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] == "migrate":
        print(migrate(sys.argv[2]))
    else:
        raise SystemExit("usage: python -m migrations (migrate <db> | restore <db> <backup>)")
