"""
Google OAuth authentication, JWT tokens, and SQLite user database for Mnfz.
"""
import base64
import hashlib
import os

import migrations
import sync
import re
import secrets
import sqlite3
import time
import json
import threading
import urllib.parse
import uuid
import jwt
from jwt import PyJWTError
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests

# ── Config ────────────────────────────────────────────────────────────────────

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
JWT_SECRET = os.environ.get("JWT_SECRET", os.environ.get("AZURE_SPEECH_KEY", os.urandom(32).hex()))
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 72

_APP_DIR = os.path.dirname(os.path.abspath(__file__))

# SQLite database path: honor MNFZ_DB_PATH (e.g., /data/mnfz_users.db on Modal
# persistent volume) so user accounts, reading progress, and preferences survive
# container restarts and deploys.
DB_PATH = os.environ.get("MNFZ_DB_PATH") or os.path.join(_APP_DIR, "mnfz_users.db")

# Waitlist entries are stored as an append-only JSONL file in MNFZ_DATA_DIR.
_DATA_DIR = os.environ.get("MNFZ_DATA_DIR", _APP_DIR)
WAITLIST_PATH = os.path.join(_DATA_DIR, "waitlist.jsonl")
_WAITLIST_LOCK = threading.Lock()

# ── SQLite ────────────────────────────────────────────────────────────────────

def get_db() -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(DB_PATH))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            google_id   TEXT UNIQUE NOT NULL,
            email       TEXT NOT NULL,
            name        TEXT NOT NULL,
            picture     TEXT,
            created_at  REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS user_docs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            doc_id      TEXT NOT NULL,
            filename    TEXT NOT NULL,
            page_count  INTEGER NOT NULL DEFAULT 0,
            file_size   INTEGER NOT NULL DEFAULT 0,
            created_at  REAL NOT NULL DEFAULT (unixepoch()),
            UNIQUE(user_id, doc_id)
        );

        CREATE TABLE IF NOT EXISTS reading_progress (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            doc_id          TEXT NOT NULL,
            current_page    INTEGER NOT NULL DEFAULT 1,
            scroll_offset   REAL NOT NULL DEFAULT 0,
            updated_at      REAL NOT NULL DEFAULT (unixepoch()),
            UNIQUE(user_id, doc_id)
        );

        CREATE INDEX IF NOT EXISTS idx_user_docs_user ON user_docs(user_id);
        CREATE INDEX IF NOT EXISTS idx_reading_progress_user ON reading_progress(user_id);

        CREATE TABLE IF NOT EXISTS user_preferences (
            user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            voice      TEXT DEFAULT '',
            engine     TEXT DEFAULT 'piper',
            theme      TEXT DEFAULT 'light',
            lang       TEXT DEFAULT 'en',
            updated_at REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS spaces (
            id          TEXT PRIMARY KEY,
            owner_key   TEXT NOT NULL,
            name        TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            color       TEXT NOT NULL DEFAULT '#1a73e8',
            created_at  REAL NOT NULL DEFAULT (unixepoch()),
            updated_at  REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS space_docs (
            space_id      TEXT NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
            doc_id        TEXT NOT NULL,
            server_doc_id TEXT NOT NULL DEFAULT '',
            filename      TEXT NOT NULL DEFAULT '',
            total_pages   INTEGER NOT NULL DEFAULT 0,
            added_at      REAL NOT NULL DEFAULT (unixepoch()),
            PRIMARY KEY (space_id, doc_id)
        );

        CREATE TABLE IF NOT EXISTS doc_chapters (
            owner_key TEXT NOT NULL,
            doc_id    TEXT NOT NULL,
            seq       INTEGER NOT NULL,
            title     TEXT NOT NULL,
            page_num  INTEGER NOT NULL,
            level     INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (owner_key, doc_id, seq)
        );

        CREATE TABLE IF NOT EXISTS anchored_notes (
            id           TEXT PRIMARY KEY,
            owner_key    TEXT NOT NULL,
            doc_id       TEXT NOT NULL,
            space_id     TEXT NOT NULL DEFAULT '',
            page_num     INTEGER NOT NULL DEFAULT 1,
            chapter_hint TEXT NOT NULL DEFAULT '',
            start_idx    INTEGER,
            end_idx      INTEGER,
            quote        TEXT NOT NULL DEFAULT '',
            text         TEXT NOT NULL DEFAULT '',
            tag          TEXT NOT NULL DEFAULT '',
            layer_id     TEXT NOT NULL DEFAULT 'highlights',
            source       TEXT NOT NULL DEFAULT 'user',
            created_at   REAL NOT NULL DEFAULT (unixepoch()),
            updated_at   REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS agent_tokens (
            id           TEXT PRIMARY KEY,
            owner_key    TEXT NOT NULL,
            label        TEXT NOT NULL DEFAULT 'WhatsApp / Hermes Agent',
            token_hash   TEXT UNIQUE NOT NULL,
            token_prefix TEXT NOT NULL,
            created_at   REAL NOT NULL DEFAULT (unixepoch()),
            last_used_at REAL
        );

        CREATE TABLE IF NOT EXISTS doc_pages (
            owner_key TEXT NOT NULL,
            doc_id    TEXT NOT NULL,
            page_num  INTEGER NOT NULL,
            text      TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (owner_key, doc_id, page_num)
        );

        CREATE TABLE IF NOT EXISTS whatsapp_links (
            owner_key    TEXT PRIMARY KEY,
            phone_e164   TEXT UNIQUE,
            link_code    TEXT UNIQUE,
            code_exp_at  REAL,
            status       TEXT NOT NULL DEFAULT 'pending',
            linked_at    REAL,
            updated_at   REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS kg_ontology_rules (
            owner_key           TEXT NOT NULL,
            space_id            TEXT NOT NULL DEFAULT '',
            custom_entities     TEXT NOT NULL DEFAULT '[]',
            custom_relations    TEXT NOT NULL DEFAULT '[]',
            governance_note     TEXT NOT NULL DEFAULT '',
            updated_at          REAL NOT NULL DEFAULT (unixepoch()),
            PRIMARY KEY (owner_key, space_id)
        );

        CREATE TABLE IF NOT EXISTS kg_entities (
            id             TEXT PRIMARY KEY,
            owner_key      TEXT NOT NULL,
            space_id       TEXT NOT NULL DEFAULT '',
            entity_type    TEXT NOT NULL,
            canonical_key  TEXT NOT NULL,
            name           TEXT NOT NULL,
            summary        TEXT NOT NULL DEFAULT '',
            aliases_json   TEXT NOT NULL DEFAULT '[]',
            doc_id         TEXT NOT NULL DEFAULT '',
            page_num       INTEGER,
            quote          TEXT NOT NULL DEFAULT '',
            source_agent   TEXT NOT NULL DEFAULT 'user',
            confidence     REAL NOT NULL DEFAULT 0.9,
            status         TEXT NOT NULL DEFAULT 'proposed',
            created_at     REAL NOT NULL DEFAULT (unixepoch()),
            updated_at     REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS kg_edges (
            id             TEXT PRIMARY KEY,
            owner_key      TEXT NOT NULL,
            space_id       TEXT NOT NULL DEFAULT '',
            from_id        TEXT NOT NULL REFERENCES kg_entities(id) ON DELETE CASCADE,
            to_id          TEXT NOT NULL REFERENCES kg_entities(id) ON DELETE CASCADE,
            relation_type  TEXT NOT NULL,
            evidence_text  TEXT NOT NULL DEFAULT '',
            doc_id         TEXT NOT NULL DEFAULT '',
            page_num       INTEGER,
            quote          TEXT NOT NULL DEFAULT '',
            source_agent   TEXT NOT NULL DEFAULT 'user',
            confidence     REAL NOT NULL DEFAULT 0.9,
            status         TEXT NOT NULL DEFAULT 'proposed',
            created_at     REAL NOT NULL DEFAULT (unixepoch()),
            updated_at     REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS oauth_clients (
            client_id      TEXT PRIMARY KEY,
            client_name    TEXT NOT NULL DEFAULT 'AI Assistant',
            redirect_uris  TEXT NOT NULL DEFAULT '[]',
            auth_method    TEXT NOT NULL DEFAULT 'none',
            created_at     REAL NOT NULL DEFAULT (unixepoch())
        );

        CREATE TABLE IF NOT EXISTS oauth_codes (
            code           TEXT PRIMARY KEY,
            client_id      TEXT NOT NULL,
            owner_key      TEXT NOT NULL,
            redirect_uri   TEXT NOT NULL,
            code_challenge TEXT NOT NULL,
            scope          TEXT NOT NULL DEFAULT 'mnfz:read mnfz:write',
            expires_at     REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS agent_pairings (
            device_hash    TEXT PRIMARY KEY,
            user_code      TEXT UNIQUE NOT NULL,
            agent_name     TEXT NOT NULL DEFAULT 'AI Agent',
            status         TEXT NOT NULL DEFAULT 'pending',
            owner_key      TEXT NOT NULL DEFAULT '',
            created_at     REAL NOT NULL DEFAULT (unixepoch()),
            expires_at     REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_spaces_owner ON spaces(owner_key);
        CREATE INDEX IF NOT EXISTS idx_space_docs_doc ON space_docs(doc_id);
        CREATE INDEX IF NOT EXISTS idx_doc_chapters_lookup ON doc_chapters(owner_key, doc_id);
        CREATE INDEX IF NOT EXISTS idx_anchored_notes_owner_doc ON anchored_notes(owner_key, doc_id);
        CREATE INDEX IF NOT EXISTS idx_anchored_notes_space ON anchored_notes(owner_key, space_id);
        CREATE INDEX IF NOT EXISTS idx_agent_tokens_owner ON agent_tokens(owner_key);
        CREATE INDEX IF NOT EXISTS idx_doc_pages_lookup ON doc_pages(owner_key, doc_id);
        CREATE INDEX IF NOT EXISTS idx_whatsapp_phone ON whatsapp_links(phone_e164);
        CREATE INDEX IF NOT EXISTS idx_kg_entities_owner ON kg_entities(owner_key, space_id);
        CREATE INDEX IF NOT EXISTS idx_kg_entities_key ON kg_entities(owner_key, canonical_key);
        CREATE INDEX IF NOT EXISTS idx_kg_edges_owner ON kg_edges(owner_key, space_id);
        CREATE INDEX IF NOT EXISTS idx_kg_edges_from ON kg_edges(from_id);
        CREATE INDEX IF NOT EXISTS idx_kg_edges_to ON kg_edges(to_id);
    """)
    conn.commit()
    conn.close()
    migrations.migrate(DB_PATH)

# ── Google OAuth ──────────────────────────────────────────────────────────────

def verify_google_token(token: str) -> dict | None:
    """Verify a Google ID token and return the payload or None."""
    if not GOOGLE_CLIENT_ID:
        return None
    try:
        idinfo = google_id_token.verify_oauth2_token(
            token, google_requests.Request(), GOOGLE_CLIENT_ID
        )
        return idinfo
    except Exception:
        return None

def get_or_create_user(google_payload: dict) -> dict:
    """Find or create a user from Google ID token payload. Returns user row dict."""
    google_id = google_payload["sub"]
    email = google_payload.get("email", "")
    name = google_payload.get("name", email)
    picture = google_payload.get("picture", "")

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE google_id = ?", (google_id,)
        ).fetchone()

        if row is None:
            conn.execute(
                "INSERT INTO users (google_id, email, name, picture) VALUES (?, ?, ?, ?)",
                (google_id, email, name, picture),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM users WHERE google_id = ?", (google_id,)
            ).fetchone()

        return dict(row)
    finally:
        conn.close()

# ── JWT ───────────────────────────────────────────────────────────────────────

def create_app_token(user: dict) -> str:
    """Generate a short-lived app JWT for API calls."""
    now = int(time.time())
    payload = {
        "sub": str(user["id"]),
        "email": user["email"],
        "name": user["name"],
        "iat": now,
        "exp": now + (JWT_EXPIRY_HOURS * 3600),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_app_token(token: str) -> dict | None:
    """Verify an app JWT and return the payload or None."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except PyJWTError:
        return None

# ── User Docs & Progress ─────────────────────────────────────────────────────

MAX_USER_CLOUD_PDFS = int(os.environ.get("MNFZ_MAX_USER_CLOUD_PDFS", "25"))


def _user_pdfs_dir(user_id: int) -> str:
    base = os.environ.get("MNFZ_DATA_DIR") or _DATA_DIR
    return os.path.join(base, "user_pdfs", str(int(user_id)))


def user_pdf_path(user_id: int, doc_id: str) -> str | None:
    if not re.fullmatch(r"[0-9a-f]{64}", (doc_id or "").strip()):
        return None
    return os.path.join(_user_pdfs_dir(user_id), f"{doc_id.strip()}.pdf")


def save_user_pdf_file(user_id: int, doc_id: str, pdf_bytes: bytes) -> bool:
    """Persist a signed-in user's PDF binary on disk so it survives logout, login, and cross-device sync.

    A full library refuses the new file. It never removes a book the reader saved earlier.
    """
    from errors import ApiError
    path = user_pdf_path(user_id, doc_id)
    if not path or not pdf_bytes:
        return False
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    if not os.path.isfile(path) and sum(n.endswith(".pdf") for n in os.listdir(folder)) >= MAX_USER_CLOUD_PDFS:
        raise ApiError("LIBRARY_FULL")
    tmp = f"{path}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(pdf_bytes)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return True


def read_user_pdf_file(user_id: int, doc_id: str) -> bytes | None:
    path = user_pdf_path(user_id, doc_id)
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def delete_user_pdf_file(user_id: int, doc_id: str) -> None:
    path = user_pdf_path(user_id, doc_id)
    if path and os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


def save_user_doc(user_id: int, doc_id: str, filename: str,
                  page_count: int = 0, file_size: int = 0):
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO user_docs (user_id, doc_id, filename, page_count, file_size, created_at)
               VALUES (?, ?, ?, ?, ?, unixepoch())
               ON CONFLICT(user_id, doc_id) DO UPDATE SET
                 filename = CASE WHEN excluded.filename != '' THEN excluded.filename ELSE user_docs.filename END,
                 page_count = CASE WHEN excluded.page_count > 0 THEN excluded.page_count ELSE user_docs.page_count END,
                 file_size = CASE WHEN excluded.file_size > 0 THEN excluded.file_size ELSE user_docs.file_size END,
                 created_at = unixepoch()""",
            (user_id, doc_id, filename, page_count, file_size),
        )
        conn.commit()
    finally:
        conn.close()

def get_user_docs(user_id: int) -> list[dict]:
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT d.*, p.current_page, p.scroll_offset,
                      (SELECT COUNT(*) FROM anchored_notes n
                       WHERE n.owner_key = ? AND n.doc_id = d.doc_id) AS note_count
               FROM user_docs d
               LEFT JOIN reading_progress p ON d.user_id = p.user_id AND d.doc_id = p.doc_id
               WHERE d.user_id = ?
               ORDER BY d.created_at DESC""",
            (f"u:{int(user_id)}", user_id),
        ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            p = user_pdf_path(user_id, item.get("doc_id") or "")
            item["has_file"] = bool(p and os.path.isfile(p))
            out.append(item)
        return out
    finally:
        conn.close()

def delete_user_doc(user_id: int, doc_id: str):
    """Remove a document, its saved PDF binary, and its reading progress for a user."""
    conn = get_db()
    try:
        conn.execute(
            "DELETE FROM user_docs WHERE user_id = ? AND doc_id = ?",
            (user_id, doc_id),
        )
        conn.execute(
            "DELETE FROM reading_progress WHERE user_id = ? AND doc_id = ?",
            (user_id, doc_id),
        )
        # Removing a book withdraws it from every assistant and drops its extracted text.
        owner = f"u:{int(user_id)}"
        for row in conn.execute("SELECT id, resources_json FROM agent_grants WHERE owner_key=?", (owner,)).fetchall():
            resources = json.loads(row["resources_json"] or "{}")
            if doc_id in resources.get("docs", []):
                resources["docs"] = [d for d in resources["docs"] if d != doc_id]
                conn.execute("UPDATE agent_grants SET resources_json=? WHERE id=?", (json.dumps(resources), row["id"]))
        conn.execute("DELETE FROM doc_pages WHERE owner_key=? AND doc_id=? AND NOT EXISTS (SELECT 1 FROM space_docs sd "
                     "JOIN spaces s ON s.id=sd.space_id WHERE s.owner_key=? AND sd.doc_id=?)",
                     (owner, doc_id, owner, doc_id))
        conn.commit()
    finally:
        conn.close()
    delete_user_pdf_file(user_id, doc_id)

def save_reading_progress(user_id: int, doc_id: str,
                          current_page: int, scroll_offset: float = 0):
    conn = get_db()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO reading_progress
               (user_id, doc_id, current_page, scroll_offset, updated_at)
               VALUES (?, ?, ?, ?, unixepoch())""",
            (user_id, doc_id, current_page, scroll_offset),
        )
        conn.commit()
    finally:
        conn.close()

def get_reading_progress(user_id: int, doc_id: str) -> dict | None:
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM reading_progress WHERE user_id = ? AND doc_id = ?",
            (user_id, doc_id),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

# ── User Preferences ────────────────────────────────────────────────────────

def save_preferences(user_id: int, voice: str = "", engine: str = "piper",
                     theme: str = "light", lang: str = "en"):
    conn = get_db()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO user_preferences
               (user_id, voice, engine, theme, lang, updated_at)
               VALUES (?, ?, ?, ?, ?, unixepoch())""",
            (user_id, voice, engine, theme, lang),
        )
        conn.commit()
    finally:
        conn.close()

def get_preferences(user_id: int) -> dict:
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM user_preferences WHERE user_id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else {"voice": "", "engine": "piper", "theme": "light", "lang": "en"}
    finally:
        conn.close()

# ── Waitlist (product launch sign-ups) ────────────────────────────────────────
# Stored as an append-only JSONL file on the persistent volume so sign-ups
# survive deploys. SQLite can't be used here (no locking on Azure Files).

def _read_waitlist() -> list[dict]:
    if not os.path.isfile(WAITLIST_PATH):
        return []
    out = []
    with open(WAITLIST_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                continue
    return out

def add_waitlist_entry(name: str, email: str, product: str = "mnfz-desktop") -> str:
    """Add a sign-up. Returns 'added' or 'exists' (email already on the list)."""
    name = name.strip()
    email = email.strip().lower()
    with _WAITLIST_LOCK:
        for e in _read_waitlist():
            if e.get("email") == email:
                return "exists"
        rec = {"name": name, "email": email, "product": product,
               "created_at": time.time()}
        os.makedirs(_DATA_DIR, exist_ok=True)
        with open(WAITLIST_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return "added"

def get_waitlist_entries(product: str | None = None) -> list[dict]:
    with _WAITLIST_LOCK:
        entries = _read_waitlist()
    if product:
        entries = [e for e in entries if e.get("product") == product]
    entries.sort(key=lambda e: e.get("created_at", 0), reverse=True)
    return entries


# ── Spaces, Document Chapters, and Anchored Notes (Phase 1) ──────────────────

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_WORD_NUMS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12",
    "الاول": "1", "الأول": "1", "الثاني": "2", "الثالث": "3", "الرابع": "4",
    "الخامس": "5", "السادس": "6", "السابع": "7", "الثامن": "8", "التاسع": "9",
    "العاشر": "10",
}


def _norm_chapter_query(s: str) -> str:
    txt = (s or "").translate(_AR_DIGITS).strip().lower()
    txt = re.sub(r"[\u064b-\u065f\u0670]", "", txt)
    for word, digit in _WORD_NUMS.items():
        txt = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", digit, txt)
    txt = re.sub(r"\s+", " ", txt)
    return txt


def build_note_deep_link(doc_id: str, page_num: int, note_id: str = "", space_id: str = "") -> str:
    from urllib.parse import urlencode
    params = {"doc": doc_id, "page": max(1, int(page_num or 1))}
    if note_id:
        params["note"] = note_id
    if space_id:
        params["space"] = space_id
    return "/?" + urlencode(params)


def list_spaces(owner_key: str) -> list[dict]:
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT s.*,
                      (SELECT COUNT(*) FROM space_docs sd WHERE sd.space_id = s.id) AS doc_count,
                      (SELECT COUNT(*) FROM anchored_notes n
                       WHERE n.owner_key = s.owner_key
                         AND (n.space_id = s.id
                              OR n.doc_id IN (SELECT sd2.doc_id FROM space_docs sd2 WHERE sd2.space_id = s.id))) AS note_count
               FROM spaces s
               WHERE s.owner_key = ?
               ORDER BY s.updated_at DESC, s.created_at DESC""",
            (owner_key,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def create_space(owner_key: str, name: str, description: str = "", color: str = "#1a73e8") -> dict:
    sid = "sp_" + uuid.uuid4().hex[:12]
    now = time.time()
    clean_name = (name or "").strip()[:120] or "Untitled Space"
    clean_desc = (description or "").strip()[:500]
    clean_color = (color or "#1a73e8").strip()[:24]
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO spaces (id, owner_key, name, description, color, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (sid, owner_key, clean_name, clean_desc, clean_color, now, now),
        )
        conn.commit()
        return {
            "id": sid, "owner_key": owner_key, "name": clean_name,
            "description": clean_desc, "color": clean_color,
            "created_at": now, "updated_at": now, "doc_count": 0, "note_count": 0,
        }
    finally:
        conn.close()


def update_space(owner_key: str, space_id: str, name: str | None = None,
                 description: str | None = None, color: str | None = None) -> dict | None:
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM spaces WHERE id = ? AND owner_key = ?", (space_id, owner_key)
        ).fetchone()
        if not row:
            return None
        new_name = (name.strip()[:120] if isinstance(name, str) and name.strip() else row["name"])
        new_desc = (description.strip()[:500] if isinstance(description, str) else row["description"])
        new_color = (color.strip()[:24] if isinstance(color, str) and color.strip() else row["color"])
        now = time.time()
        conn.execute(
            "UPDATE spaces SET name = ?, description = ?, color = ?, updated_at = ? WHERE id = ? AND owner_key = ?",
            (new_name, new_desc, new_color, now, space_id, owner_key),
        )
        conn.commit()
        return {**dict(row), "name": new_name, "description": new_desc, "color": new_color, "updated_at": now}
    finally:
        conn.close()


def delete_space(owner_key: str, space_id: str) -> bool:
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM spaces WHERE id = ? AND owner_key = ?", (space_id, owner_key))
        conn.execute("UPDATE anchored_notes SET space_id = '' WHERE owner_key = ? AND space_id = ?", (owner_key, space_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def get_space_detail(owner_key: str, space_id: str) -> dict | None:
    conn = get_db()
    try:
        srow = conn.execute(
            "SELECT * FROM spaces WHERE id = ? AND owner_key = ?", (space_id, owner_key)
        ).fetchone()
        if not srow:
            return None
        docs = [
            dict(r) for r in conn.execute(
                "SELECT * FROM space_docs WHERE space_id = ? ORDER BY added_at DESC", (space_id,)
            ).fetchall()
        ]
        doc_ids = [d["doc_id"] for d in docs]
        doc_names = {d["doc_id"]: d["filename"] for d in docs}
        notes = list_anchored_notes(owner_key, space_id=space_id, extra_doc_ids=doc_ids)
        for n in notes:
            if not n.get("filename"):
                n["filename"] = doc_names.get(n["doc_id"], "")
        return {
            **dict(srow),
            "docs": docs,
            "notes": notes,
            "doc_count": len(docs),
            "note_count": len(notes),
        }
    finally:
        conn.close()


def add_doc_to_space(owner_key: str, space_id: str, doc_id: str,
                     filename: str = "", server_doc_id: str = "", total_pages: int = 0) -> bool:
    conn = get_db()
    try:
        srow = conn.execute(
            "SELECT id FROM spaces WHERE id = ? AND owner_key = ?", (space_id, owner_key)
        ).fetchone()
        if not srow:
            return False
        now = time.time()
        conn.execute(
            """INSERT INTO space_docs (space_id, doc_id, server_doc_id, filename, total_pages, added_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(space_id, doc_id) DO UPDATE SET
                 server_doc_id = CASE WHEN excluded.server_doc_id != '' THEN excluded.server_doc_id ELSE space_docs.server_doc_id END,
                 filename = CASE WHEN excluded.filename != '' THEN excluded.filename ELSE space_docs.filename END,
                 total_pages = CASE WHEN excluded.total_pages > 0 THEN excluded.total_pages ELSE space_docs.total_pages END""",
            (space_id, doc_id.strip()[:160], (server_doc_id or "").strip()[:128],
             (filename or "").strip()[:240], max(0, int(total_pages or 0)), now),
        )
        conn.execute("UPDATE spaces SET updated_at = ? WHERE id = ?", (now, space_id))
        conn.commit()
        return True
    finally:
        conn.close()


def remove_doc_from_space(owner_key: str, space_id: str, doc_id: str) -> bool:
    conn = get_db()
    try:
        srow = conn.execute(
            "SELECT id FROM spaces WHERE id = ? AND owner_key = ?", (space_id, owner_key)
        ).fetchone()
        if not srow:
            return False
        cur = conn.execute("DELETE FROM space_docs WHERE space_id = ? AND doc_id = ?", (space_id, doc_id))
        conn.execute("UPDATE spaces SET updated_at = ? WHERE id = ?", (time.time(), space_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def save_doc_chapters(owner_key: str, doc_id: str, chapters: list[dict]) -> int:
    if not doc_id or not chapters:
        return 0
    conn = get_db()
    try:
        conn.execute("DELETE FROM doc_chapters WHERE owner_key = ? AND doc_id = ?", (owner_key, doc_id))
        rows = []
        for idx, ch in enumerate(chapters[:300]):
            title = str(ch.get("title") or "").strip()[:240]
            try:
                page = max(1, int(ch.get("page") or ch.get("page_num") or 1))
            except (TypeError, ValueError):
                page = 1
            try:
                level = max(1, min(6, int(ch.get("level") or 1)))
            except (TypeError, ValueError):
                level = 1
            if title:
                rows.append((owner_key, doc_id, idx, title, page, level))
        if rows:
            conn.executemany(
                "INSERT INTO doc_chapters (owner_key, doc_id, seq, title, page_num, level) VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def get_doc_chapters(owner_key: str, doc_id: str) -> list[dict]:
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT seq, title, page_num AS page, level FROM doc_chapters WHERE owner_key = ? AND doc_id = ? ORDER BY seq ASC",
            (owner_key, doc_id),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def resolve_chapter_to_page(owner_key: str, doc_id: str, chapter_hint: str) -> tuple[int | None, str]:
    """Resolve a human chapter reference ('Chapter 6', 'الفصل 6', '7.3 Answers') into (page_num, matched_title)."""
    hint = (chapter_hint or "").strip()
    if not hint:
        return None, ""
    chapters = get_doc_chapters(owner_key, doc_id)
    if not chapters:
        return None, ""
    q = _norm_chapter_query(hint)
    # 1. Exact or substring title match
    for ch in chapters:
        nt = _norm_chapter_query(ch["title"])
        if q == nt or (len(q) >= 3 and q in nt):
            return int(ch["page"]), ch["title"]
    # 2. Numeric chapter match (e.g. "chapter 6", "ch 6", "الفصل السادس", "6")
    m = re.search(r"(?:chapter|ch\.?|section|part|unit|الفصل|الباب|الوحدة|القسم)?\s*(\d+(?:\.\d+)*)", q)
    if m:
        num = m.group(1)
        pat = re.compile(rf"(?:^|\b)(?:chapter|ch\.?|section|part|unit|الفصل|الباب|الوحدة|القسم)?\s*{re.escape(num)}(?:\b|[:.\-–—\s]|$)")
        for ch in chapters:
            nt = _norm_chapter_query(ch["title"])
            if pat.search(nt):
                return int(ch["page"]), ch["title"]
    # 3. Token overlap fallback
    q_tokens = {t for t in re.split(r"[^\w\u0600-\u06FF]+", q) if len(t) >= 2}
    if q_tokens:
        best_score, best_ch = 0, None
        for ch in chapters:
            nt_tokens = {t for t in re.split(r"[^\w\u0600-\u06FF]+", _norm_chapter_query(ch["title"])) if len(t) >= 2}
            score = len(q_tokens & nt_tokens)
            if score > best_score:
                best_score, best_ch = score, ch
        if best_ch and best_score >= max(1, len(q_tokens) // 2):
            return int(best_ch["page"]), best_ch["title"]
    return None, ""


def _serialize_note(row: dict) -> dict:
    d = dict(row)
    return {
        "id": d["id"],
        "doc_id": d["doc_id"],
        "space_id": d.get("space_id") or "",
        "page": int(d.get("page_num") or 1),
        "chapter_hint": d.get("chapter_hint") or "",
        "startIdx": d.get("start_idx"),
        "endIdx": d.get("end_idx"),
        "quote": d.get("quote") or "",
        "text": d.get("text") or "",
        "tag": d.get("tag") or "",
        "layerId": d.get("layer_id") or "highlights",
        "source": d.get("source") or "user",
        "ts": int(float(d.get("updated_at") or d.get("created_at") or time.time()) * 1000),
        "deep_link": build_note_deep_link(d["doc_id"], int(d.get("page_num") or 1), d["id"], d.get("space_id") or ""),
        "kind": d.get("kind") or "note",
        "anchor_state": d.get("anchor_state") or "legacy",
        "origin": "assistant" if d.get("actor_kind") == "agent" else "reader",
        "author": d.get("actor_label") or "",
        "review": d.get("review") or "unreviewed",
        "purpose": d.get("purpose") or "",
        "reason": d.get("reason") or "",
        "parent_id": d.get("parent_id") or "",
        "rev": int(d.get("rev") or 1),
        **{name: json.loads(d.get(column) or "null") for name, column in (
            ("bbox", "bbox_json"), ("rects", "rects_json"), ("first_rect", "first_rect_json"),
            ("geometry", "geometry_json"))},
        "page_fp": d.get("page_fp") or "",
    }


def upsert_anchored_note(
    owner_key: str,
    doc_id: str,
    page: int | None = None,
    text: str = "",
    quote: str = "",
    tag: str = "",
    layer_id: str = "highlights",
    source: str = "user",
    space_id: str = "",
    chapter_hint: str = "",
    note_id: str = "",
    start_idx: int | None = None,
    end_idx: int | None = None,
    ts_ms: int | None = None,
) -> tuple[dict, str]:
    """Create or update an anchored note. Resolves chapter_hint -> page_num when page is omitted."""
    resolved_title = ""
    if chapter_hint and (page is None or int(page) <= 0):
        res_page, resolved_title = resolve_chapter_to_page(owner_key, doc_id, chapter_hint)
        page_num = res_page if res_page is not None else 1
    else:
        page_num = max(1, int(page or 1))
        if chapter_hint:
            _, resolved_title = resolve_chapter_to_page(owner_key, doc_id, chapter_hint)

    nid = (note_id or "").strip()[:80] or f"sn_{int(time.time()*1000)}_{uuid.uuid4().hex[:6]}"
    now = (ts_ms / 1000.0) if ts_ms else time.time()
    clean_source = source if source in ("user", "agent", "voice_note", "hermes", "whatsapp") else "user"
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO anchored_notes
               (id, owner_key, doc_id, space_id, page_num, chapter_hint, start_idx, end_idx,
                quote, text, tag, layer_id, source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 space_id = CASE WHEN excluded.space_id != '' THEN excluded.space_id ELSE anchored_notes.space_id END,
                 page_num = excluded.page_num,
                 chapter_hint = CASE WHEN excluded.chapter_hint != '' THEN excluded.chapter_hint ELSE anchored_notes.chapter_hint END,
                 anchor_state = CASE WHEN anchored_notes.start_idx IS NOT excluded.start_idx
                     OR anchored_notes.end_idx IS NOT excluded.end_idx OR anchored_notes.page_num != excluded.page_num
                     THEN 'legacy' ELSE anchored_notes.anchor_state END,
                 start_idx = excluded.start_idx,
                 end_idx = excluded.end_idx,
                 quote = excluded.quote,
                 text = excluded.text,
                 tag = excluded.tag,
                 layer_id = excluded.layer_id,
                 source = excluded.source,
                 rev = anchored_notes.rev + (anchored_notes.text != excluded.text
                     OR anchored_notes.start_idx IS NOT excluded.start_idx
                     OR anchored_notes.end_idx IS NOT excluded.end_idx),
                 updated_at = excluded.updated_at
               WHERE anchored_notes.owner_key = excluded.owner_key AND anchored_notes.actor_kind != 'agent'
                 AND anchored_notes.deleted_at IS NULL""",
            (
                nid, owner_key, doc_id.strip()[:160], (space_id or "").strip()[:64],
                page_num, (resolved_title or chapter_hint or "").strip()[:180],
                start_idx, end_idx,
                (quote or "")[:600], (text or "")[:4000], (tag or "")[:32],
                (layer_id or "highlights")[:48], clean_source, now, now,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM anchored_notes WHERE id = ? AND owner_key = ?", (nid, owner_key)
        ).fetchone()
        return _serialize_note(row), resolved_title
    finally:
        conn.close()


def list_anchored_notes(
    owner_key: str,
    doc_id: str = "",
    space_id: str = "",
    extra_doc_ids: list[str] | None = None,
) -> list[dict]:
    conn = get_db()
    try:
        if doc_id:
            rows = conn.execute(
                """SELECT * FROM anchored_notes
                   WHERE owner_key = ? AND doc_id = ? AND deleted_at IS NULL AND review != 'dismissed'
                   ORDER BY updated_at DESC, created_at DESC""",
                (owner_key, doc_id),
            ).fetchall()
        elif space_id:
            doc_ids = list(extra_doc_ids or [])
            if not doc_ids:
                doc_ids = [
                    r["doc_id"] for r in conn.execute(
                        "SELECT doc_id FROM space_docs WHERE space_id = ?", (space_id,)
                    ).fetchall()
                ]
            if doc_ids:
                placeholders = ",".join("?" for _ in doc_ids)
                rows = conn.execute(
                    f"""SELECT * FROM anchored_notes
                        WHERE owner_key = ? AND deleted_at IS NULL AND review != 'dismissed' AND (space_id = ? OR doc_id IN ({placeholders}))
                        ORDER BY updated_at DESC, created_at DESC""",
                    (owner_key, space_id, *doc_ids),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT * FROM anchored_notes
                       WHERE owner_key = ? AND space_id = ? AND deleted_at IS NULL AND review != 'dismissed'
                       ORDER BY updated_at DESC, created_at DESC""",
                    (owner_key, space_id),
                ).fetchall()
        else:
            rows = conn.execute(
                """SELECT * FROM anchored_notes
                   WHERE owner_key = ? AND deleted_at IS NULL AND review != 'dismissed'
                   ORDER BY updated_at DESC, created_at DESC
                   LIMIT 500""",
                (owner_key,),
            ).fetchall()
        return [_serialize_note(r) for r in rows]
    finally:
        conn.close()


def delete_anchored_note(owner_key: str, note_id: str) -> bool:
    """Tombstone, so other devices learn about the deletion and a late update cannot revive it."""
    conn = get_db()
    try:
        row = conn.execute("SELECT doc_id, rev FROM anchored_notes WHERE id=? AND owner_key=? AND deleted_at IS NULL",
                           (note_id, owner_key)).fetchone()
        if not row:
            return False
        conn.execute("UPDATE anchored_notes SET deleted_at=?, rev=rev+1, updated_at=? WHERE id=? AND owner_key=?",
                     (time.time(), time.time(), note_id, owner_key))
        sync.record_change(conn, owner_key, "note", note_id, row["doc_id"], row["rev"] + 1, "delete")
        conn.commit()
        return True
    finally:
        conn.close()


# ── Personal Agent Tokens (WhatsApp / Hermes) & Document Page Search ─────────

def _hash_agent_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_agent_token(owner_key: str, label: str = "WhatsApp / Hermes Agent") -> dict:
    """Create a revocable personal API token (mnfz_pat_...) stored SHA-256 hashed in SQLite."""
    raw = "mnfz_pat_" + secrets.token_urlsafe(28)
    tid = "tok_" + uuid.uuid4().hex[:10]
    prefix = raw[:16] + "…"
    now = time.time()
    clean_label = (label or "WhatsApp / Hermes Agent").strip()[:80]
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO agent_tokens (id, owner_key, label, token_hash, token_prefix, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (tid, owner_key, clean_label, _hash_agent_token(raw), prefix, now),
        )
        conn.commit()
        return {
            "id": tid,
            "label": clean_label,
            "token": raw,
            "token_prefix": prefix,
            "created_at": now,
        }
    finally:
        conn.close()


def list_agent_tokens(owner_key: str) -> list[dict]:
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT id, label, token_prefix, created_at, last_used_at
               FROM agent_tokens WHERE owner_key = ? ORDER BY created_at DESC""",
            (owner_key,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def revoke_agent_token(owner_key: str, token_id: str) -> bool:
    conn = get_db()
    try:
        cur = conn.execute(
            "DELETE FROM agent_tokens WHERE id = ? AND owner_key = ?", (token_id, owner_key)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def resolve_agent_token_owner(raw_token: str) -> str | None:
    """Resolve an mnfz_pat_... token to its owner_key, updating last_used_at."""
    tok = (raw_token or "").strip()
    if not tok.startswith("mnfz_pat_"):
        return None
    h = _hash_agent_token(tok)
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, owner_key FROM agent_tokens WHERE token_hash = ?", (h,)
        ).fetchone()
        if not row:
            return None
        conn.execute("UPDATE agent_tokens SET last_used_at = ? WHERE id = ?", (time.time(), row["id"]))
        conn.commit()
        return row["owner_key"]
    finally:
        conn.close()


def save_doc_pages_text(owner_key: str, doc_id: str, pages: list[dict]) -> int:
    """Persist lightweight extracted page text for agent search & read_pages tools."""
    if not owner_key or not doc_id or not pages:
        return 0
    conn = get_db()
    try:
        conn.execute("DELETE FROM doc_pages WHERE owner_key = ? AND doc_id = ?", (owner_key, doc_id))
        rows = []
        for idx, p in enumerate(pages[:1000], start=1):
            txt = (p.get("text") or "").strip()[:12000]
            if txt:
                rows.append((owner_key, doc_id, idx, txt))
        if rows:
            conn.executemany(
                "INSERT INTO doc_pages (owner_key, doc_id, page_num, text) VALUES (?, ?, ?, ?)",
                rows,
            )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def get_doc_pages_text(owner_key: str, doc_id: str, start_page: int = 1, end_page: int = 5) -> list[dict]:
    lo = max(1, int(start_page or 1))
    hi = max(lo, min(lo + 14, int(end_page or lo)))  # cap at 15 pages per call
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT page_num AS page, text FROM doc_pages
               WHERE owner_key = ? AND doc_id = ? AND page_num BETWEEN ? AND ?
               ORDER BY page_num ASC""",
            (owner_key, doc_id, lo, hi),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def search_space_content(owner_key: str, space_id: str, query: str, limit: int = 12) -> list[dict]:
    """Search across all attached PDFs (and notes) inside a Space and return deep-linked snippets."""
    q = (query or "").strip()
    if not q:
        return []
    ql = q.lower()
    terms = [t for t in re.split(r"\s+", ql) if len(t) >= 2] or [ql]
    conn = get_db()
    try:
        srow = conn.execute(
            "SELECT id FROM spaces WHERE id = ? AND owner_key = ?", (space_id, owner_key)
        ).fetchone()
        if not srow:
            return []
        docs = [
            dict(r) for r in conn.execute(
                "SELECT doc_id, server_doc_id, filename FROM space_docs WHERE space_id = ?", (space_id,)
            ).fetchall()
        ]
        # Map both client doc_id and server_doc_id -> canonical doc metadata
        doc_keys: dict[str, dict] = {}
        for d in docs:
            doc_keys[d["doc_id"]] = d
            if d.get("server_doc_id"):
                doc_keys[d["server_doc_id"]] = d
        hits = []
        if doc_keys:
            placeholders = ",".join("?" for _ in doc_keys)
            rows = conn.execute(
                f"""SELECT doc_id, page_num, text FROM doc_pages
                    WHERE owner_key = ? AND doc_id IN ({placeholders})""",
                (owner_key, *doc_keys.keys()),
            ).fetchall()
            seen_pages: set[tuple[str, int]] = set()
            for r in rows:
                txt = r["text"] or ""
                tl = txt.lower()
                score = sum(tl.count(t) for t in terms)
                if score <= 0:
                    continue
                meta = doc_keys.get(r["doc_id"], {})
                canon_id = meta.get("doc_id") or r["doc_id"]
                pkey = (canon_id, int(r["page_num"]))
                if pkey in seen_pages:
                    continue
                seen_pages.add(pkey)
                pos = tl.find(terms[0])
                start = max(0, pos - 90) if pos >= 0 else 0
                snippet = txt[start:start + 260].strip()
                hits.append({
                    "kind": "page",
                    "score": score,
                    "doc_id": canon_id,
                    "filename": meta.get("filename") or canon_id,
                    "page": int(r["page_num"]),
                    "snippet": snippet,
                    "deep_link": build_note_deep_link(canon_id, int(r["page_num"]), space_id=space_id),
                })
        # Also search notes in this Space
        for n in list_anchored_notes(owner_key, space_id=space_id):
            combined = f"{n.get('chapter_hint','')} {n.get('quote','')} {n.get('text','')}".lower()
            score = sum(combined.count(t) for t in terms)
            if score > 0:
                hits.append({
                    "kind": "note",
                    "score": score + 1,
                    "doc_id": n["doc_id"],
                    "note_id": n["id"],
                    "filename": doc_keys.get(n["doc_id"], {}).get("filename") or n["doc_id"],
                    "page": n["page"],
                    "snippet": (n.get("text") or n.get("quote") or "")[:260],
                    "deep_link": n["deep_link"],
                })
        hits.sort(key=lambda h: h["score"], reverse=True)
        return hits[:max(1, min(30, int(limit or 12)))]
    finally:
        conn.close()


# ── Server-Managed WhatsApp Linking (Zero-Setup Non-Technical Flow) ──────────

def _normalize_phone(raw: str) -> str:
    digits = re.sub(r"[^\d]", "", (raw or "").strip())
    if len(digits) < 7 or len(digits) > 16:
        return ""
    return "+" + digits


def get_whatsapp_link(owner_key: str) -> dict:
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM whatsapp_links WHERE owner_key = ?", (owner_key,)).fetchone()
        if not row:
            return {"status": "disconnected", "phone": "", "link_code": ""}
        d = dict(row)
        return {
            "status": d.get("status") or "disconnected",
            "phone": d.get("phone_e164") or "",
            "link_code": d.get("link_code") or "",
            "linked_at": d.get("linked_at"),
        }
    finally:
        conn.close()


def create_or_refresh_whatsapp_code(owner_key: str, phone_hint: str = "") -> dict:
    """Create a short human-friendly pairing code (LINK-XXXXXX) or directly link a phone hint."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "LINK-" + "".join(secrets.choice(alphabet) for _ in range(6))
    now = time.time()
    exp = now + 24 * 3600
    clean_phone = _normalize_phone(phone_hint) if phone_hint else ""
    conn = get_db()
    try:
        existing = conn.execute("SELECT * FROM whatsapp_links WHERE owner_key = ?", (owner_key,)).fetchone()
        if existing and existing["status"] == "connected" and not clean_phone:
            return get_whatsapp_link(owner_key)
        if clean_phone:
            # Release phone from any stale row first
            conn.execute("UPDATE whatsapp_links SET phone_e164 = NULL, status = 'disconnected' WHERE phone_e164 = ? AND owner_key != ?", (clean_phone, owner_key))
        conn.execute(
            """INSERT INTO whatsapp_links (owner_key, phone_e164, link_code, code_exp_at, status, linked_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(owner_key) DO UPDATE SET
                 phone_e164 = CASE WHEN excluded.phone_e164 IS NOT NULL THEN excluded.phone_e164 ELSE whatsapp_links.phone_e164 END,
                 link_code = excluded.link_code,
                 code_exp_at = excluded.code_exp_at,
                 status = excluded.status,
                 linked_at = excluded.linked_at,
                 updated_at = excluded.updated_at""",
            (
                owner_key,
                clean_phone or None,
                code,
                exp,
                "connected" if clean_phone else "pending",
                now if clean_phone else None,
                now,
            ),
        )
        conn.commit()
        return get_whatsapp_link(owner_key)
    finally:
        conn.close()


def verify_whatsapp_link_code(phone_raw: str, code_raw: str) -> str | None:
    """Called by WhatsApp webhook when a user sends 'LINK-XXXXXX' from their phone."""
    phone = _normalize_phone(phone_raw)
    code = (code_raw or "").strip().upper()
    if not phone or not code:
        return None
    now = time.time()
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT owner_key, code_exp_at FROM whatsapp_links WHERE link_code = ?", (code,)
        ).fetchone()
        if not row:
            return None
        if row["code_exp_at"] and float(row["code_exp_at"]) < now:
            return None
        owner_key = row["owner_key"]
        conn.execute("UPDATE whatsapp_links SET phone_e164 = NULL, status = 'disconnected' WHERE phone_e164 = ? AND owner_key != ?", (phone, owner_key))
        conn.execute(
            "UPDATE whatsapp_links SET phone_e164 = ?, status = 'connected', linked_at = ?, updated_at = ? WHERE owner_key = ?",
            (phone, now, now, owner_key),
        )
        conn.commit()
        return owner_key
    finally:
        conn.close()


def resolve_whatsapp_owner(phone_raw: str) -> str | None:
    phone = _normalize_phone(phone_raw)
    if not phone:
        return None
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT owner_key FROM whatsapp_links WHERE phone_e164 = ? AND status = 'connected'", (phone,)
        ).fetchone()
        return row["owner_key"] if row else None
    finally:
        conn.close()


def disconnect_whatsapp_link(owner_key: str) -> bool:
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM whatsapp_links WHERE owner_key = ?", (owner_key,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def get_latest_owner_doc(owner_key: str) -> dict | None:
    """Return the user's most recently attached or annotated document for zero-friction WhatsApp note pinning."""
    conn = get_db()
    try:
        row = conn.execute(
            """SELECT sd.doc_id, sd.filename, sd.space_id
               FROM space_docs sd
               JOIN spaces s ON s.id = sd.space_id
               WHERE s.owner_key = ?
               ORDER BY sd.added_at DESC LIMIT 1""",
            (owner_key,),
        ).fetchone()
        if row:
            return dict(row)
        row2 = conn.execute(
            """SELECT doc_id, '' AS filename, space_id FROM anchored_notes
               WHERE owner_key = ? ORDER BY updated_at DESC LIMIT 1""",
            (owner_key,),
        ).fetchone()
        if row2:
            return dict(row2)
        row3 = conn.execute(
            """SELECT doc_id, '' AS filename, '' AS space_id FROM doc_chapters
               WHERE owner_key = ? LIMIT 1""",
            (owner_key,),
        ).fetchone()
        return dict(row3) if row3 else None
    finally:
        conn.close()


def search_all_knowledge(owner_key: str, query: str, space_id: str = "", limit: int = 12) -> list[dict]:
    """Search across all PDFs and anchored notes owned by owner_key (or scoped to one space_id)."""
    if space_id:
        return search_space_content(owner_key, space_id, query, limit=limit)
    q = (query or "").strip()
    if not q:
        return []
    ql = q.lower()
    terms = [t for t in re.split(r"\s+", ql) if len(t) >= 2] or [ql]
    conn = get_db()
    try:
        # Map known filenames from space_docs
        doc_names: dict[str, str] = {}
        for r in conn.execute(
            """SELECT sd.doc_id, sd.server_doc_id, sd.filename
               FROM space_docs sd JOIN spaces s ON s.id = sd.space_id
               WHERE s.owner_key = ?""",
            (owner_key,),
        ).fetchall():
            if r["filename"]:
                doc_names[r["doc_id"]] = r["filename"]
                if r["server_doc_id"]:
                    doc_names[r["server_doc_id"]] = r["filename"]
        hits = []
        for r in conn.execute(
            "SELECT doc_id, page_num, text FROM doc_pages WHERE owner_key = ?", (owner_key,)
        ).fetchall():
            txt = r["text"] or ""
            tl = txt.lower()
            score = sum(tl.count(t) for t in terms)
            if score <= 0:
                continue
            pos = tl.find(terms[0])
            start = max(0, pos - 90) if pos >= 0 else 0
            hits.append({
                "kind": "page",
                "score": score,
                "doc_id": r["doc_id"],
                "filename": doc_names.get(r["doc_id"], r["doc_id"]),
                "page": int(r["page_num"]),
                "snippet": txt[start:start + 260].strip(),
                "deep_link": build_note_deep_link(r["doc_id"], int(r["page_num"])),
            })
        for n in list_anchored_notes(owner_key):
            combined = f"{n.get('chapter_hint','')} {n.get('quote','')} {n.get('text','')}".lower()
            score = sum(combined.count(t) for t in terms)
            if score > 0:
                hits.append({
                    "kind": "note",
                    "score": score + 1,
                    "doc_id": n["doc_id"],
                    "note_id": n["id"],
                    "filename": doc_names.get(n["doc_id"], n["doc_id"]),
                    "page": n["page"],
                    "snippet": (n.get("text") or n.get("quote") or "")[:260],
                    "deep_link": n["deep_link"],
                })
        hits.sort(key=lambda h: h["score"], reverse=True)
        return hits[:max(1, min(30, int(limit or 12)))]
    finally:
        conn.close()


def list_owner_docs_summary(owner_key: str) -> list[dict]:
    """Return a concise list of all PDFs known to the agent gateway for this owner."""
    conn = get_db()
    try:
        by_id: dict[str, dict] = {}
        for r in conn.execute(
            """SELECT sd.doc_id, sd.server_doc_id, sd.filename, sd.total_pages, sd.space_id
               FROM space_docs sd JOIN spaces s ON s.id = sd.space_id
               WHERE s.owner_key = ? ORDER BY sd.added_at DESC""",
            (owner_key,),
        ).fetchall():
            by_id[r["doc_id"]] = dict(r)
        for r in conn.execute(
            "SELECT doc_id, COUNT(*) AS pages FROM doc_pages WHERE owner_key = ? GROUP BY doc_id",
            (owner_key,),
        ).fetchall():
            if r["doc_id"] not in by_id:
                by_id[r["doc_id"]] = {
                    "doc_id": r["doc_id"], "server_doc_id": r["doc_id"],
                    "filename": r["doc_id"], "total_pages": int(r["pages"]), "space_id": "",
                }
        return list(by_id.values())
    finally:
        conn.close()


# ── Ontology-Governed Knowledge Graph (Shared Multi-Agent Source of Truth) ───

CORE_KG_ENTITY_TYPES = (
    "Document",
    "Concept",
    "Claim",
    "Evidence",
    "Method",
    "Question",
    "Note",
)

CORE_KG_RELATION_TYPES = (
    "DEFINES",
    "SUPPORTS",
    "CONTRADICTS",
    "EXTENDS",
    "USES_METHOD",
    "ANSWERS",
    "CRITIQUES",
    "MENTIONED_IN",
)


def _kg_canonical_key(name: str) -> str:
    txt = (name or "").translate(_AR_DIGITS).strip().lower()
    txt = re.sub(r"[\u064b-\u065f\u0670]", "", txt)
    txt = re.sub(r"[^\w\u0600-\u06FF]+", "-", txt).strip("-")
    return txt[:120]


def get_kg_ontology(owner_key: str, space_id: str = "") -> dict:
    """Return the active bridging ontology (core + user custom types & governance rules)."""
    conn = get_db()
    try:
        custom_e: list[str] = []
        custom_r: list[str] = []
        gov_notes: list[str] = []
        scopes = [""] + ([space_id] if space_id else [])
        for sc in scopes:
            row = conn.execute(
                "SELECT * FROM kg_ontology_rules WHERE owner_key = ? AND space_id = ?",
                (owner_key, sc),
            ).fetchone()
            if not row:
                continue
            try:
                for x in json.loads(row["custom_entities"] or "[]"):
                    if isinstance(x, str) and x.strip() and x.strip() not in custom_e:
                        custom_e.append(x.strip()[:40])
            except Exception:
                pass
            try:
                for x in json.loads(row["custom_relations"] or "[]"):
                    if isinstance(x, str) and x.strip() and x.strip().upper() not in custom_r:
                        custom_r.append(x.strip().upper()[:40])
            except Exception:
                pass
            if (row["governance_note"] or "").strip():
                gov_notes.append(row["governance_note"].strip())

        entity_types = list(CORE_KG_ENTITY_TYPES) + [x for x in custom_e if x not in CORE_KG_ENTITY_TYPES]
        relation_types = list(CORE_KG_RELATION_TYPES) + [x for x in custom_r if x not in CORE_KG_RELATION_TYPES]
        return {
            "space_id": space_id or "",
            "core_entity_types": list(CORE_KG_ENTITY_TYPES),
            "core_relation_types": list(CORE_KG_RELATION_TYPES),
            "custom_entity_types": custom_e,
            "custom_relation_types": custom_r,
            "entity_types": entity_types,
            "relation_types": relation_types,
            "governance_note": " | ".join(gov_notes) if gov_notes else (
                "Always ground entities and edges with doc_id + page_num when derived from a PDF, "
                "reuse existing canonical entities via aliases instead of duplicating, and mark source_agent honestly."
            ),
        }
    finally:
        conn.close()


def save_kg_ontology(
    owner_key: str,
    space_id: str = "",
    custom_entity_types: list[str] | None = None,
    custom_relation_types: list[str] | None = None,
    governance_note: str | None = None,
) -> dict:
    clean_e = []
    for x in (custom_entity_types or [])[:30]:
        s = re.sub(r"[^A-Za-z0-9_\u0600-\u06FF -]", "", str(x or "")).strip()[:40]
        if s and s not in CORE_KG_ENTITY_TYPES and s not in clean_e:
            clean_e.append(s)
    clean_r = []
    for x in (custom_relation_types or [])[:30]:
        s = re.sub(r"[^A-Za-z0-9_]", "_", str(x or "").strip().upper()).strip("_")[:40]
        if s and s not in CORE_KG_RELATION_TYPES and s not in clean_r:
            clean_r.append(s)
    note_str = (governance_note or "").strip()[:600]
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO kg_ontology_rules (owner_key, space_id, custom_entities, custom_relations, governance_note, updated_at)
               VALUES (?, ?, ?, ?, ?, unixepoch())
               ON CONFLICT(owner_key, space_id) DO UPDATE SET
                 custom_entities = excluded.custom_entities,
                 custom_relations = excluded.custom_relations,
                 governance_note = excluded.governance_note,
                 updated_at = unixepoch()""",
            (owner_key, (space_id or "").strip()[:64], json.dumps(clean_e, ensure_ascii=False),
             json.dumps(clean_r, ensure_ascii=False), note_str),
        )
        conn.commit()
    finally:
        conn.close()
    return get_kg_ontology(owner_key, space_id=space_id)


def _serialize_kg_entity(row: dict) -> dict:
    d = dict(row)
    try:
        aliases = json.loads(d.get("aliases_json") or "[]")
        if not isinstance(aliases, list):
            aliases = []
    except Exception:
        aliases = []
    doc_id = d.get("doc_id") or ""
    page_num = d.get("page_num")
    deep_link = build_note_deep_link(doc_id, int(page_num or 1), space_id=d.get("space_id") or "") if doc_id else ""
    return {
        "id": d["id"],
        "space_id": d.get("space_id") or "",
        "type": d["entity_type"],
        "canonical_key": d["canonical_key"],
        "name": d["name"],
        "summary": d.get("summary") or "",
        "aliases": aliases,
        "doc_id": doc_id,
        "page": int(page_num) if page_num is not None else None,
        "quote": d.get("quote") or "",
        "source_agent": d.get("source_agent") or "user",
        "confidence": round(float(d.get("confidence") if d.get("confidence") is not None else 0.9), 2),
        "status": d.get("status") or "proposed",
        "deep_link": deep_link,
        "updated_at": d.get("updated_at"),
    }


def _serialize_kg_edge(row: dict) -> dict:
    d = dict(row)
    doc_id = d.get("doc_id") or ""
    page_num = d.get("page_num")
    deep_link = build_note_deep_link(doc_id, int(page_num or 1), space_id=d.get("space_id") or "") if doc_id else ""
    return {
        "id": d["id"],
        "space_id": d.get("space_id") or "",
        "from_id": d["from_id"],
        "to_id": d["to_id"],
        "relation": d["relation_type"],
        "evidence": d.get("evidence_text") or "",
        "doc_id": doc_id,
        "page": int(page_num) if page_num is not None else None,
        "quote": d.get("quote") or "",
        "source_agent": d.get("source_agent") or "user",
        "confidence": round(float(d.get("confidence") if d.get("confidence") is not None else 0.9), 2),
        "status": d.get("status") or "proposed",
        "deep_link": deep_link,
        "updated_at": d.get("updated_at"),
    }


def _resolve_valid_entity_type(ontology: dict, raw_type: str) -> str | None:
    cand = (raw_type or "").strip()
    if not cand:
        return None
    for allowed in ontology["entity_types"]:
        if allowed.lower() == cand.lower():
            return allowed
    return None


def _resolve_valid_relation_type(ontology: dict, raw_rel: str) -> str | None:
    cand = re.sub(r"[\s-]+", "_", (raw_rel or "").strip().upper())
    if not cand:
        return None
    for allowed in ontology["relation_types"]:
        if allowed.upper() == cand:
            return allowed
    return None


def _find_matching_kg_entity(conn: sqlite3.Connection, owner_key: str, name_or_id: str,
                             aliases: list[str] | None = None) -> sqlite3.Row | None:
    raw = (name_or_id or "").strip()
    if not raw:
        return None
    # 1. Direct ID lookup
    if raw.startswith("kge_"):
        row = conn.execute(
            "SELECT * FROM kg_entities WHERE id = ? AND owner_key = ?", (raw, owner_key)
        ).fetchone()
        if row:
            return row
    # 2. Canonical key match (name or any supplied alias)
    cand_keys = {_kg_canonical_key(raw)}
    for a in (aliases or []):
        k = _kg_canonical_key(a)
        if k:
            cand_keys.add(k)
    cand_keys.discard("")
    if not cand_keys:
        return None
    placeholders = ",".join("?" for _ in cand_keys)
    row = conn.execute(
        f"SELECT * FROM kg_entities WHERE owner_key = ? AND canonical_key IN ({placeholders}) ORDER BY updated_at DESC LIMIT 1",
        (owner_key, *cand_keys),
    ).fetchone()
    if row:
        return row
    # 3. Check existing aliases_json for cross-agent deduplication
    for r in conn.execute(
        "SELECT * FROM kg_entities WHERE owner_key = ? ORDER BY updated_at DESC LIMIT 500",
        (owner_key,),
    ).fetchall():
        try:
            existing_aliases = json.loads(r["aliases_json"] or "[]")
        except Exception:
            existing_aliases = []
        existing_keys = {_kg_canonical_key(a) for a in existing_aliases if isinstance(a, str)}
        if cand_keys & existing_keys:
            return r
    return None


def upsert_kg_entity(
    owner_key: str,
    name: str,
    entity_type: str = "Concept",
    summary: str = "",
    aliases: list[str] | None = None,
    space_id: str = "",
    doc_id: str = "",
    page: int | None = None,
    quote: str = "",
    source_agent: str = "user",
    confidence: float = 0.9,
    status: str = "",
) -> tuple[dict, bool]:
    """Ontology-validated canonical entity upsert with alias deduplication. Returns (entity, merged)."""
    clean_name = (name or "").strip()[:180]
    if not clean_name:
        raise ValueError("Entity name is required.")
    ont = get_kg_ontology(owner_key, space_id=space_id)
    valid_type = _resolve_valid_entity_type(ont, entity_type)
    if not valid_type:
        raise ValueError(
            f"Unknown entity_type '{entity_type}'. Allowed by ontology: {', '.join(ont['entity_types'])}"
        )
    ckey = _kg_canonical_key(clean_name)
    if not ckey:
        raise ValueError("Entity name must contain letters or digits.")
    clean_aliases = []
    for a in (aliases or [])[:20]:
        as_str = str(a or "").strip()[:120]
        if as_str and as_str.lower() != clean_name.lower() and as_str not in clean_aliases:
            clean_aliases.append(as_str)
    clean_agent = re.sub(r"[^A-Za-z0-9_ .-]", "", (source_agent or "user").strip())[:40] or "user"
    clean_conf = max(0.0, min(1.0, float(confidence if confidence is not None else 0.9)))
    clean_status = status if status in ("verified", "proposed") else ("verified" if clean_agent == "user" else "proposed")
    clean_page = int(page) if page is not None and str(page).strip() != "" and int(page) >= 1 else None
    now = time.time()

    conn = get_db()
    try:
        existing = _find_matching_kg_entity(conn, owner_key, clean_name, clean_aliases)
        if existing:
            try:
                old_aliases = json.loads(existing["aliases_json"] or "[]")
            except Exception:
                old_aliases = []
            merged_aliases = list(old_aliases)
            # If collaborating agent used a variant name, record it as an alias on the canonical node
            if clean_name.lower() != existing["name"].lower() and clean_name not in merged_aliases:
                merged_aliases.append(clean_name)
            for a in clean_aliases:
                if a.lower() != existing["name"].lower() and a not in merged_aliases:
                    merged_aliases.append(a)
            old_sum = (existing["summary"] or "").strip()
            new_sum = (summary or "").strip()
            if new_sum and new_sum.lower() not in old_sum.lower():
                merged_sum = f"{old_sum} | {new_sum}"[:1200] if old_sum else new_sum[:1200]
            else:
                merged_sum = old_sum
            merged_status = "verified" if (existing["status"] == "verified" or clean_status == "verified") else "proposed"
            merged_conf = max(float(existing["confidence"] or 0.5), clean_conf)
            merged_doc = existing["doc_id"] or (doc_id or "").strip()[:160]
            merged_page = existing["page_num"] if existing["page_num"] is not None else clean_page
            merged_quote = existing["quote"] or (quote or "").strip()[:400]
            merged_space = existing["space_id"] or (space_id or "").strip()[:64]
            conn.execute(
                """UPDATE kg_entities
                   SET summary = ?, aliases_json = ?, space_id = ?, doc_id = ?, page_num = ?,
                       quote = ?, confidence = ?, status = ?, updated_at = ?
                   WHERE id = ? AND owner_key = ?""",
                (
                    merged_sum, json.dumps(merged_aliases[:25], ensure_ascii=False), merged_space,
                    merged_doc, merged_page, merged_quote, merged_conf, merged_status, now,
                    existing["id"], owner_key,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM kg_entities WHERE id = ?", (existing["id"],)).fetchone()
            return _serialize_kg_entity(row), True

        eid = "kge_" + uuid.uuid4().hex[:12]
        conn.execute(
            """INSERT INTO kg_entities
               (id, owner_key, space_id, entity_type, canonical_key, name, summary, aliases_json,
                doc_id, page_num, quote, source_agent, confidence, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                eid, owner_key, (space_id or "").strip()[:64], valid_type, ckey, clean_name,
                (summary or "").strip()[:1200], json.dumps(clean_aliases, ensure_ascii=False),
                (doc_id or "").strip()[:160], clean_page, (quote or "").strip()[:400],
                clean_agent, clean_conf, clean_status, now, now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM kg_entities WHERE id = ?", (eid,)).fetchone()
        return _serialize_kg_entity(row), False
    finally:
        conn.close()


def add_kg_edge(
    owner_key: str,
    from_entity: str,
    relation_type: str,
    to_entity: str,
    evidence_text: str = "",
    space_id: str = "",
    doc_id: str = "",
    page: int | None = None,
    quote: str = "",
    source_agent: str = "user",
    confidence: float = 0.9,
    from_type: str = "Concept",
    to_type: str = "Concept",
) -> dict:
    """Create an ontology-validated directed edge between two canonical entities (auto-resolving names/aliases)."""
    ont = get_kg_ontology(owner_key, space_id=space_id)
    valid_rel = _resolve_valid_relation_type(ont, relation_type)
    if not valid_rel:
        raise ValueError(
            f"Unknown relation_type '{relation_type}'. Allowed by ontology: {', '.join(ont['relation_types'])}"
        )
    conn = get_db()
    try:
        from_row = _find_matching_kg_entity(conn, owner_key, from_entity)
        to_row = _find_matching_kg_entity(conn, owner_key, to_entity)
    finally:
        conn.close()

    if from_row is None:
        from_ent, _ = upsert_kg_entity(
            owner_key, from_entity, entity_type=from_type, space_id=space_id,
            doc_id=doc_id, page=page, source_agent=source_agent, confidence=confidence,
        )
        from_id = from_ent["id"]
    else:
        from_id = from_row["id"]

    if to_row is None:
        to_ent, _ = upsert_kg_entity(
            owner_key, to_entity, entity_type=to_type, space_id=space_id,
            doc_id=doc_id, page=page, source_agent=source_agent, confidence=confidence,
        )
        to_id = to_ent["id"]
    else:
        to_id = to_row["id"]

    if from_id == to_id:
        raise ValueError("Cannot connect an entity to itself.")

    clean_agent = re.sub(r"[^A-Za-z0-9_ .-]", "", (source_agent or "user").strip())[:40] or "user"
    clean_conf = max(0.0, min(1.0, float(confidence if confidence is not None else 0.9)))
    clean_status = "verified" if clean_agent == "user" else "proposed"
    clean_page = int(page) if page is not None and str(page).strip() != "" and int(page) >= 1 else None
    now = time.time()

    conn = get_db()
    try:
        existing = conn.execute(
            """SELECT * FROM kg_edges
               WHERE owner_key = ? AND from_id = ? AND to_id = ? AND relation_type = ?""",
            (owner_key, from_id, to_id, valid_rel),
        ).fetchone()
        if existing:
            old_ev = (existing["evidence_text"] or "").strip()
            new_ev = (evidence_text or "").strip()
            merged_ev = f"{old_ev} | {new_ev}"[:800] if (old_ev and new_ev and new_ev.lower() not in old_ev.lower()) else (old_ev or new_ev[:800])
            conn.execute(
                """UPDATE kg_edges
                   SET evidence_text = ?, doc_id = CASE WHEN doc_id = '' THEN ? ELSE doc_id END,
                       page_num = COALESCE(page_num, ?), quote = CASE WHEN quote = '' THEN ? ELSE quote END,
                       confidence = MAX(confidence, ?), updated_at = ?
                   WHERE id = ?""",
                (merged_ev, (doc_id or "").strip()[:160], clean_page, (quote or "").strip()[:400], clean_conf, now, existing["id"]),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM kg_edges WHERE id = ?", (existing["id"],)).fetchone()
            return _serialize_kg_edge(row)

        edge_id = "kgr_" + uuid.uuid4().hex[:12]
        conn.execute(
            """INSERT INTO kg_edges
               (id, owner_key, space_id, from_id, to_id, relation_type, evidence_text,
                doc_id, page_num, quote, source_agent, confidence, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                edge_id, owner_key, (space_id or "").strip()[:64], from_id, to_id, valid_rel,
                (evidence_text or "").strip()[:800], (doc_id or "").strip()[:160], clean_page,
                (quote or "").strip()[:400], clean_agent, clean_conf, clean_status, now, now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM kg_edges WHERE id = ?", (edge_id,)).fetchone()
        return _serialize_kg_edge(row)
    finally:
        conn.close()


def query_kg_subgraph(
    owner_key: str,
    query: str = "",
    space_id: str = "",
    doc_id: str = "",
    entity_id: str = "",
    hops: int = 2,
    limit: int = 40,
) -> dict:
    """Return a compact, token-efficient 1-2 hop subgraph around matching entities/docs."""
    max_hops = max(1, min(2, int(hops or 2)))
    max_nodes = max(5, min(100, int(limit or 40)))
    conn = get_db()
    try:
        if space_id:
            all_ent_rows = conn.execute(
                "SELECT * FROM kg_entities WHERE owner_key = ? AND (space_id = ? OR space_id = '') ORDER BY updated_at DESC LIMIT 300",
                (owner_key, space_id),
            ).fetchall()
            all_edge_rows = conn.execute(
                "SELECT * FROM kg_edges WHERE owner_key = ? AND (space_id = ? OR space_id = '') ORDER BY updated_at DESC LIMIT 600",
                (owner_key, space_id),
            ).fetchall()
        else:
            all_ent_rows = conn.execute(
                "SELECT * FROM kg_entities WHERE owner_key = ? ORDER BY updated_at DESC LIMIT 300",
                (owner_key,),
            ).fetchall()
            all_edge_rows = conn.execute(
                "SELECT * FROM kg_edges WHERE owner_key = ? ORDER BY updated_at DESC LIMIT 600",
                (owner_key,),
            ).fetchall()

        gone = ("dismissed", "hidden")          # the reader put these away
        ents_by_id = {r["id"]: _serialize_kg_entity(r) for r in all_ent_rows if r["status"] not in gone}
        edges_all = [_serialize_kg_edge(r) for r in all_edge_rows
                     if r["status"] not in gone and r["from_id"] in ents_by_id and r["to_id"] in ents_by_id]

        # No filter -> return most recent compact graph slice
        if not (query or doc_id or entity_id):
            selected_ids = list(ents_by_id.keys())[:max_nodes]
            sel_set = set(selected_ids)
            sel_edges = [e for e in edges_all if e["from_id"] in sel_set and e["to_id"] in sel_set]
            return {
                "entities": [ents_by_id[i] for i in selected_ids],
                "edges": sel_edges,
                "total_entities": len(ents_by_id),
                "total_edges": len(edges_all),
            }

        # Find seed entities
        seeds: set[str] = set()
        if entity_id and entity_id in ents_by_id:
            seeds.add(entity_id)
        if doc_id:
            for eid, ent in ents_by_id.items():
                if ent["doc_id"] == doc_id:
                    seeds.add(eid)
            for ed in edges_all:
                if ed["doc_id"] == doc_id:
                    seeds.add(ed["from_id"])
                    seeds.add(ed["to_id"])
        if query:
            ql = query.strip().lower()
            qkey = _kg_canonical_key(query)
            terms = [t for t in re.split(r"\s+", ql) if len(t) >= 2] or [ql]
            for eid, ent in ents_by_id.items():
                hay = f"{ent['name']} {ent['summary']} {' '.join(ent['aliases'])} {ent['type']}".lower()
                if (qkey and qkey == ent["canonical_key"]) or any(t in hay for t in terms):
                    seeds.add(eid)

        # Expand 1..2 hops
        visited = set(seeds)
        frontier = set(seeds)
        for _ in range(max_hops):
            nxt: set[str] = set()
            for ed in edges_all:
                if ed["from_id"] in frontier and ed["to_id"] not in visited:
                    nxt.add(ed["to_id"])
                elif ed["to_id"] in frontier and ed["from_id"] not in visited:
                    nxt.add(ed["from_id"])
            visited.update(nxt)
            frontier = nxt
            if len(visited) >= max_nodes:
                break

        sel_ids = list(visited)[:max_nodes]
        sel_set = set(sel_ids)
        sel_edges = [e for e in edges_all if e["from_id"] in sel_set and e["to_id"] in sel_set]
        return {
            "entities": [ents_by_id[i] for i in sel_ids],
            "edges": sel_edges,
            "seed_ids": list(seeds),
            "total_entities": len(ents_by_id),
            "total_edges": len(edges_all),
        }
    finally:
        conn.close()


def set_kg_entity_status(owner_key: str, entity_id: str, status: str) -> bool:
    if status not in ("verified", "proposed"):
        return False
    conn = get_db()
    try:
        cur = conn.execute(
            "UPDATE kg_entities SET status = ?, updated_at = unixepoch() WHERE id = ? AND owner_key = ?",
            (status, entity_id, owner_key),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_kg_entity(owner_key: str, entity_id: str) -> bool:
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM kg_entities WHERE id = ? AND owner_key = ?", (entity_id, owner_key))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_kg_edge(owner_key: str, edge_id: str) -> bool:
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM kg_edges WHERE id = ? AND owner_key = ?", (edge_id, owner_key))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ── MCP OAuth 2.1 (Dynamic Client Registration + PKCE S256) ──────────────────

def _is_safe_oauth_redirect_uri(uri: str) -> bool:
    raw = (uri or "").strip()
    if not raw or len(raw) > 512 or any(c.isspace() for c in raw):
        return False
    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme in ("javascript", "data", "vbscript", "file", "blob", ""):
        return False
    if scheme == "https":
        return bool(parsed.netloc)
    if scheme == "http":
        host = (parsed.hostname or "").lower()
        return host in ("localhost", "127.0.0.1", "::1")
    # Allow native desktop/IDE custom URI schemes (e.g. cursor://, vscode://, claude://, antigravity://)
    return bool(re.match(r"^[a-z][a-z0-9+.-]{1,31}$", scheme))


def register_oauth_client(
    client_name: str,
    redirect_uris: list[str],
    token_endpoint_auth_method: str = "none",
) -> dict:
    clean_uris = [u.strip() for u in (redirect_uris or []) if isinstance(u, str) and _is_safe_oauth_redirect_uri(u)]
    if not clean_uris:
        raise ValueError("At least one valid redirect_uri is required (https://, http://localhost, or custom app scheme).")
    name = re.sub(r"[\r\n\t]+", " ", (client_name or "AI Assistant").strip())[:80] or "AI Assistant"
    auth_method = token_endpoint_auth_method if token_endpoint_auth_method in ("none", "client_secret_post") else "none"
    cid = "mnfz_cli_" + secrets.token_urlsafe(12)
    now = time.time()
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO oauth_clients (client_id, client_name, redirect_uris, auth_method, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (cid, name, json.dumps(clean_uris), auth_method, now),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "client_id": cid,
        "client_name": name,
        "redirect_uris": clean_uris,
        "grant_types": ["authorization_code"],
        "response_types": ["code"],
        "token_endpoint_auth_method": auth_method,
        "client_id_issued_at": int(now),
    }


def get_oauth_client(client_id: str) -> dict | None:
    cid = (client_id or "").strip()
    if not cid:
        return None
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM oauth_clients WHERE client_id = ?", (cid,)).fetchone()
        if not row:
            return None
        try:
            uris = json.loads(row["redirect_uris"] or "[]")
        except Exception:
            uris = []
        return {
            "client_id": row["client_id"],
            "client_name": row["client_name"],
            "redirect_uris": uris,
            "auth_method": row["auth_method"],
        }
    finally:
        conn.close()


def create_oauth_code(
    client_id: str,
    owner_key: str,
    redirect_uri: str,
    code_challenge: str,
    scope: str = "mnfz:read mnfz:write",
) -> str:
    code = "mnfz_code_" + secrets.token_urlsafe(24)
    exp = time.time() + 300.0
    conn = get_db()
    try:
        conn.execute("DELETE FROM oauth_codes WHERE expires_at < ?", (time.time(),))
        conn.execute(
            """INSERT INTO oauth_codes (code, client_id, owner_key, redirect_uri, code_challenge, scope, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (code, client_id, owner_key, redirect_uri, code_challenge, scope[:120], exp),
        )
        conn.commit()
    finally:
        conn.close()
    return code


def consume_oauth_code(
    code: str,
    client_id: str,
    redirect_uri: str,
    code_verifier: str,
) -> dict:
    raw_code = (code or "").strip()
    if not raw_code or not code_verifier:
        raise ValueError("Missing authorization code or PKCE code_verifier.")
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM oauth_codes WHERE code = ?", (raw_code,)).fetchone()
        if not row:
            raise ValueError("Invalid or already-used authorization code.")
        # Always delete single-use code on attempt
        conn.execute("DELETE FROM oauth_codes WHERE code = ?", (raw_code,))
        conn.commit()
        if float(row["expires_at"]) < time.time():
            raise ValueError("Authorization code expired.")
        if row["client_id"] != (client_id or "").strip():
            raise ValueError("client_id mismatch.")
        if row["redirect_uri"] != (redirect_uri or "").strip():
            raise ValueError("redirect_uri mismatch.")
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        if not secrets.compare_digest(computed, row["code_challenge"]):
            raise ValueError("PKCE code_verifier failed S256 verification.")
        client = conn.execute("SELECT client_name FROM oauth_clients WHERE client_id = ?", (row["client_id"],)).fetchone()
        client_label = (client["client_name"] if client else "AI Assistant")[:48]
        owner_key = row["owner_key"]
        scope = row["scope"] or "mnfz:read mnfz:write"
    finally:
        conn.close()

    tok = create_agent_token(owner_key, label=f"OAuth: {client_label}")
    return {
        "access_token": tok["token"],
        "token_type": "Bearer",
        "scope": scope,
    }


# ── Agent Device Pairing Flow (RFC 8628-style, zero secrets in chat!) ────────

_PAIR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _normalize_user_code(raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", (raw or "").upper())
    if clean.startswith("MNFZ") and len(clean) == 8:
        return f"MNFZ-{clean[4:]}"
    if len(clean) == 4:
        return f"MNFZ-{clean}"
    return (raw or "").strip().upper()[:24]


def start_agent_pairing(agent_name: str = "AI Agent") -> dict:
    """Start a short-lived device pairing request. Agent gets a private device_code and a safe user_code link."""
    clean_name = re.sub(r"[\r\n\t]+", " ", (agent_name or "AI Agent").strip())[:60] or "AI Agent"
    device_code = "mnfz_dev_" + secrets.token_urlsafe(32)
    device_hash = _hash_agent_token(device_code)
    now = time.time()
    expires_at = now + 600.0  # 10 minutes
    conn = get_db()
    try:
        conn.execute("DELETE FROM agent_pairings WHERE expires_at < ?", (now,))
        user_code = ""
        for _ in range(12):
            suffix = "".join(secrets.choice(_PAIR_ALPHABET) for _ in range(4))
            cand = f"MNFZ-{suffix}"
            if not conn.execute("SELECT 1 FROM agent_pairings WHERE user_code = ?", (cand,)).fetchone():
                user_code = cand
                break
        if not user_code:
            user_code = "MNFZ-" + secrets.token_hex(3).upper()
        conn.execute(
            """INSERT INTO agent_pairings (device_hash, user_code, agent_name, status, owner_key, created_at, expires_at)
               VALUES (?, ?, ?, 'pending', '', ?, ?)""",
            (device_hash, user_code, clean_name, now, expires_at),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "device_code": device_code,
        "user_code": user_code,
        "agent_name": clean_name,
        "expires_in": 600,
        "interval": 3,
    }


def get_agent_pairing_by_user_code(user_code: str) -> dict | None:
    norm = _normalize_user_code(user_code)
    if not norm:
        return None
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM agent_pairings WHERE user_code = ?", (norm,)).fetchone()
        if not row or float(row["expires_at"]) < time.time():
            return None
        return {
            "user_code": row["user_code"],
            "agent_name": row["agent_name"],
            "status": row["status"],
            "expires_at": row["expires_at"],
        }
    finally:
        conn.close()


def decide_agent_pairing(user_code: str, owner_key: str, allow: bool) -> dict | None:
    norm = _normalize_user_code(user_code)
    if not norm:
        return None
    now = time.time()
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM agent_pairings WHERE user_code = ?", (norm,)).fetchone()
        if not row or float(row["expires_at"]) < now or row["status"] != "pending":
            return None
        new_status = "approved" if allow else "denied"
        conn.execute(
            "UPDATE agent_pairings SET status = ?, owner_key = ? WHERE user_code = ?",
            (new_status, owner_key if allow else "", norm),
        )
        conn.commit()
        return {"user_code": norm, "agent_name": row["agent_name"], "status": new_status}
    finally:
        conn.close()


def poll_agent_pairing(device_code: str) -> dict:
    """Poll pairing status using private device_code. Mints & delivers Bearer token ONCE upon approval."""
    raw = (device_code or "").strip()
    if not raw:
        return {"status": "expired", "error": "Missing device_code."}
    dhash = _hash_agent_token(raw)
    now = time.time()
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM agent_pairings WHERE device_hash = ?", (dhash,)).fetchone()
        if not row:
            return {"status": "expired", "error": "Invalid, expired, or already completed pairing."}
        if float(row["expires_at"]) < now:
            conn.execute("DELETE FROM agent_pairings WHERE device_hash = ?", (dhash,))
            conn.commit()
            return {"status": "expired", "error": "Pairing code expired. Start a new pairing request."}
        st = row["status"]
        if st == "pending":
            return {"status": "authorization_pending", "user_code": row["user_code"], "interval": 3}
        if st == "denied":
            conn.execute("DELETE FROM agent_pairings WHERE device_hash = ?", (dhash,))
            conn.commit()
            return {"status": "access_denied", "error": "The user declined the connection request."}
        if st == "approved" and row["owner_key"]:
            owner_key = row["owner_key"]
            agent_name = (row["agent_name"] or "AI Agent")[:48]
            # Consume immediately so the token can only be claimed ONCE
            conn.execute("DELETE FROM agent_pairings WHERE device_hash = ?", (dhash,))
            conn.commit()
        else:
            return {"status": "expired", "error": "Pairing is no longer valid."}
    finally:
        conn.close()

    tok = create_agent_token(owner_key, label=f"Paired: {agent_name}")
    return {
        "status": "approved",
        "access_token": tok["token"],
        "token_type": "Bearer",
        "agent_name": agent_name,
    }


# ── Compact Mnjm Brief Export & Universal Chat-Reply Importer ────────────────

def export_mnjm_brief(
    owner_key: str,
    query: str = "",
    space_id: str = "",
    doc_id: str = "",
    limit: int = 25,
    include_notes: bool = False,
) -> dict:
    """Build a compact, token-saving Markdown brief of the user's Mnjm graph & active docs for any chat AI."""
    ont = get_kg_ontology(owner_key, space_id=space_id)
    sub = query_kg_subgraph(owner_key, query=query, space_id=space_id, doc_id=doc_id, hops=2, limit=limit)
    docs = list_owner_docs_summary(owner_key)[:10]
    notes = list_anchored_notes(owner_key, doc_id=doc_id, space_id=space_id)[:8] if include_notes else []

    ents = sub.get("entities") or []
    edges = sub.get("edges") or []
    name_by_id = {e["id"]: e["name"] for e in ents}

    lines = [
        "# Mnjm Context Brief (from Mnfz)",
        "",
        f"- **Categories:** {', '.join(ont['entity_types'])}",
        f"- **Relations:** {', '.join(ont['relation_types'])}",
        f"- **Rule:** {ont['governance_note']}",
    ]
    if docs:
        lines.append("")
        lines.append("## Active Documents")
        for d in docs:
            title = d.get("filename") or d["doc_id"]
            lines.append(f"- {title} (`doc_id: {d['doc_id']}`, {d.get('total_pages', 0)} pages)")

    lines.append("")
    lines.append(f"## Mnjm Ideas ({len(ents)} shown of {sub.get('total_entities', len(ents))})")
    if ents:
        for e in ents:
            al = f" [aka: {', '.join(e['aliases'])}]" if e.get("aliases") else ""
            pg = f" (p. {e['page']})" if e.get("page") else ""
            sm = f": {e['summary']}" if e.get("summary") else ""
            lines.append(f"- [{e['type']}] {e['name']}{al}{sm}{pg}")
    else:
        lines.append("- (No ideas recorded in Mnjm yet)")

    if edges:
        lines.append("")
        lines.append(f"## Connections ({len(edges)})")
        for ed in edges:
            fn = name_by_id.get(ed["from_id"], ed["from_id"])
            tn = name_by_id.get(ed["to_id"], ed["to_id"])
            ev = f" — {ed['evidence']}" if ed.get("evidence") else ""
            lines.append(f"- {fn} -> {ed['relation']} -> {tn}{ev}")

    if notes:
        lines.append("")
        lines.append(f"## Recent Page Notes ({len(notes)})")
        for n in notes:
            ch = f" / {n['chapter_hint']}" if n.get("chapter_hint") else ""
            lines.append(f"- Note (p. {n['page']}{ch}): {n['text'][:200]}")

    lines.extend([
        "",
        "---",
        "When replying with new ideas to save back into Mnjm, you can include lines like:",
        "- [Concept] Idea Name: Short summary (p. 6)",
        "- Idea A -> SUPPORTS -> Idea B (short reason)",
        "- Note (p. 6): Important takeaway to pin on page 6",
    ])
    md = "\n".join(lines)
    approx_tokens = max(1, (len(md) + 3) // 4)
    return {
        "brief_markdown": md,
        "approx_tokens": approx_tokens,
        "entity_count": len(ents),
        "edge_count": len(edges),
        "note_count": len(notes),
    }


_IMP_ENTITY_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?\[([A-Za-z0-9_\u0600-\u06FF -]{2,40})\]\s*((?:[^:\n—–|\[]|\[aka:[^\]]*\])+?)(?:\s*[:—–-]\s*(.+?))?\s*$",
    re.IGNORECASE,
)
_IMP_EDGE_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(.+?)\s*(?:->|-->|—|--\[)\s*([A-Za-z0-9_]+)\s*(?:->|-->|→|\]-->|\]->)\s*(.+?)\s*$"
)
_IMP_NOTE_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:Note|ملاحظة)\s*(?:\(\s*(?:p\.?|page|ص|صفحة)\s*([0-9٠-٩]+)\s*\)|\[\s*(?:p\.?|page|ص|صفحة)\s*([0-9٠-٩]+)\s*\])\s*[:—–-]\s*(.+?)\s*$",
    re.IGNORECASE,
)
_IMP_PAGE_TRAIL_RE = re.compile(r"\(\s*(?:p\.?|page|ص|صفحة)\s*([0-9٠-٩]+)\s*\)\s*$", re.IGNORECASE)


def _extract_trailing_page(txt: str) -> tuple[str, int | None]:
    m = _IMP_PAGE_TRAIL_RE.search(txt or "")
    if not m:
        return (txt or "").strip(), None
    pg_str = m.group(1).translate(_AR_DIGITS)
    cleaned = txt[: m.start()].strip()
    try:
        pg = int(pg_str)
        return cleaned, (pg if pg >= 1 else None)
    except Exception:
        return cleaned, None


def import_mnjm_text(
    owner_key: str,
    text: str,
    source_agent: str = "External Assistant",
    space_id: str = "",
    doc_id: str = "",
) -> dict:
    """Parse pasted JSON or structured Markdown bullets from any AI chat into Mnjm with strict ontology validation."""
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Paste text or JSON to import into Mnjm.")

    ont = get_kg_ontology(owner_key, space_id=space_id)
    added_ents = 0
    merged_ents = 0
    added_edges = 0
    added_notes = 0
    skipped: list[str] = []

    # 1. Try JSON payload (either raw JSON or fenced ```json ... ```)
    json_blob = None
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw, re.IGNORECASE)
    if fenced:
        try:
            json_blob = json.loads(fenced.group(1))
        except Exception:
            json_blob = None
    elif raw.startswith("{") and raw.endswith("}"):
        try:
            json_blob = json.loads(raw)
        except Exception:
            json_blob = None

    if isinstance(json_blob, dict):
        for item in (json_blob.get("entities") or [])[:50]:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            etype = _resolve_valid_entity_type(ont, str(item.get("type") or item.get("entity_type") or "Concept"))
            if not etype:
                skipped.append(f"Unknown category '{item.get('type') or item.get('entity_type')}' for {item.get('name')}")
                continue
            try:
                _, merged = upsert_kg_entity(
                    owner_key=owner_key,
                    name=str(item["name"]),
                    entity_type=etype,
                    summary=str(item.get("summary") or ""),
                    aliases=item.get("aliases") if isinstance(item.get("aliases"), list) else [],
                    space_id=space_id,
                    doc_id=str(item.get("doc_id") or doc_id or ""),
                    page=item.get("page"),
                    source_agent=source_agent,
                )
                if merged:
                    merged_ents += 1
                else:
                    added_ents += 1
            except ValueError as ve:
                skipped.append(str(ve))

        for item in (json_blob.get("relations") or json_blob.get("edges") or [])[:50]:
            if not isinstance(item, dict):
                continue
            f_e = str(item.get("from") or item.get("from_entity") or "").strip()
            t_e = str(item.get("to") or item.get("to_entity") or "").strip()
            rel = str(item.get("relation") or item.get("relation_type") or "").strip()
            if not (f_e and t_e and rel):
                continue
            try:
                add_kg_edge(
                    owner_key=owner_key,
                    from_entity=f_e,
                    relation_type=rel,
                    to_entity=t_e,
                    evidence_text=str(item.get("evidence") or item.get("evidence_text") or ""),
                    space_id=space_id,
                    doc_id=str(item.get("doc_id") or doc_id or ""),
                    page=item.get("page"),
                    source_agent=source_agent,
                )
                added_edges += 1
            except ValueError as ve:
                skipped.append(str(ve))

        target_doc = doc_id
        for item in (json_blob.get("notes") or [])[:30]:
            if not isinstance(item, dict) or not item.get("text"):
                continue
            ndoc = str(item.get("doc_id") or target_doc or "").strip()
            if not ndoc:
                skipped.append("Skipped note (no active PDF document yet).")
                continue
            upsert_anchored_note(
                owner_key=owner_key,
                doc_id=ndoc,
                page=max(1, int(item.get("page") or 1)),
                text=f"[{source_agent}] {str(item['text']).strip()}",
                space_id=space_id,
                source="agent",
            )
            added_notes += 1

        return {
            "ok": True,
            "entities_added": added_ents,
            "entities_merged": merged_ents,
            "relations_added": added_edges,
            "notes_added": added_notes,
            "skipped": skipped[:10],
        }

    # 2. Structured Markdown / bullet parser (works on natural chat assistant replies!)
    target_doc = doc_id
    for line in raw.splitlines()[:200]:
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("---"):
            continue
        # 2a. Page note: "- Note (p. 6): ..."
        mn = _IMP_NOTE_RE.match(s)
        if mn:
            pg = int((mn.group(1) or mn.group(2)).translate(_AR_DIGITS))
            ntxt = mn.group(3).strip()
            if target_doc and ntxt:
                upsert_anchored_note(
                    owner_key=owner_key,
                    doc_id=target_doc,
                    page=max(1, pg),
                    text=f"[{source_agent}] {ntxt}",
                    space_id=space_id,
                    source="agent",
                )
                added_notes += 1
            else:
                skipped.append(f"Skipped page {pg} note (open or upload a PDF first).")
            continue

        # 2b. Relation: "- Idea A -> SUPPORTS -> Idea B (evidence)"
        mr = _IMP_EDGE_RE.match(s)
        if mr:
            f_e = mr.group(1).strip().strip("*`")
            rel = mr.group(2).strip()
            rest = mr.group(3).strip()
            ev = ""
            m_ev = re.match(r"^(.+?)\s*(?:\(([^)]{3,220})\)|—\s*(.+))$", rest)
            if m_ev:
                t_e = m_ev.group(1).strip().strip("*`")
                ev = (m_ev.group(2) or m_ev.group(3) or "").strip()
            else:
                t_e = rest.strip("*`")
            try:
                add_kg_edge(
                    owner_key=owner_key,
                    from_entity=f_e,
                    relation_type=rel,
                    to_entity=t_e,
                    evidence_text=ev,
                    space_id=space_id,
                    doc_id=doc_id,
                    source_agent=source_agent,
                )
                added_edges += 1
            except ValueError as ve:
                skipped.append(str(ve))
            continue

        # 2c. Entity: "- [Concept] Name: summary (p. 6)"
        me = _IMP_ENTITY_RE.match(s)
        if me:
            raw_type = me.group(1).strip()
            valid_type = _resolve_valid_entity_type(ont, raw_type)
            if not valid_type:
                skipped.append(f"Unknown category '[{raw_type}]'")
                continue
            ename_raw = me.group(2).strip().strip("*`")
            esum_raw = (me.group(3) or "").strip()
            aliases = []
            m_aka = re.search(r"\[aka:\s*([^\]]+)\]", ename_raw, re.IGNORECASE)
            if m_aka:
                aliases = [a.strip() for a in m_aka.group(1).split(",") if a.strip()]
                ename_raw = (ename_raw[: m_aka.start()] + ename_raw[m_aka.end() :]).strip()
            esum, pg = _extract_trailing_page(esum_raw)
            if pg is None:
                ename_raw, pg = _extract_trailing_page(ename_raw)
            try:
                _, merged = upsert_kg_entity(
                    owner_key=owner_key,
                    name=ename_raw,
                    entity_type=valid_type,
                    summary=esum,
                    aliases=aliases,
                    space_id=space_id,
                    doc_id=doc_id,
                    page=pg,
                    source_agent=source_agent,
                )
                if merged:
                    merged_ents += 1
                else:
                    added_ents += 1
            except ValueError as ve:
                skipped.append(str(ve))

    return {
        "ok": True,
        "entities_added": added_ents,
        "entities_merged": merged_ents,
        "relations_added": added_edges,
        "notes_added": added_notes,
        "skipped": skipped[:10],
    }
