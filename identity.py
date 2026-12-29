"""Accounts, browser sessions, consent and scoped assistant grants.

Only digests of secrets are stored. Every check is deny-by-default.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
import urllib.parse
from contextlib import contextmanager
from dataclasses import dataclass, field

import auth
from errors import ApiError

SESSION_COOKIE = "mnfz_session"
CONSENT_COOKIE = "mnfz_consent"
SESSION_TTL = 30 * 86400
GRANT_TTL = 7 * 86400
ACCESS_TTL = 3600
CODE_TTL = 90
PENDING_TTL = 600
PAIR_TTL = 600
SCOPES = ("books:read", "notes:read", "annotations:suggest", "mnjm:read", "mnjm:suggest", "pdf:add")
# Shared books only. Kept out of SCOPES because it is never combined with access to a library.
TOGETHER_SCOPE = "together:join"
_PAIR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@dataclass(frozen=True)
class Principal:
    kind: str                      # user | agent | guest | local
    owner_key: str
    user_id: int = 0
    grant_id: str = ""
    label: str = ""
    scopes: frozenset = field(default_factory=frozenset)
    docs: frozenset = field(default_factory=frozenset)
    spaces: frozenset = field(default_factory=frozenset)
    audience: str = ""
    together: frozenset = field(default_factory=frozenset)

    @property
    def actor_id(self) -> str:
        return self.grant_id if self.kind == "agent" else self.owner_key

    def need(self, scope: str) -> None:
        if scope not in self.scopes:
            raise ApiError("SCOPE_REQUIRED")


def digest(value: str) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


@contextmanager
def write_tx():
    """A short exclusive write transaction, so check-then-act cannot race."""
    conn = auth.get_db()
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _one(sql: str, args: tuple) -> dict | None:
    conn = auth.get_db()
    try:
        row = conn.execute(sql, args).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def rate_limit(bucket: str, limit: int, window: int) -> None:
    now = time.time()
    with write_tx() as conn:
        conn.execute("DELETE FROM rate_events WHERE at < ?", (now - 3600,))
        used = conn.execute("SELECT COUNT(*) FROM rate_events WHERE bucket=? AND at>?",
                            (bucket, now - window)).fetchone()[0]
        if used >= limit:
            raise ApiError("RATE_LIMITED", retry_after=window)
        conn.execute("INSERT INTO rate_events VALUES (?, ?)", (bucket, now))


# ── Browser sessions ─────────────────────────────────────────────────────────

def get_user(user_id: int) -> dict | None:
    row = _one("SELECT id, email, name, picture FROM users WHERE id=?", (int(user_id),))
    return row and {**row, "picture": row.get("picture") or ""}


def create_session(user_id: int, previous: str = "") -> tuple[str, str]:
    raw, csrf, now = "mnfz_ws_" + secrets.token_urlsafe(32), secrets.token_urlsafe(24), time.time()
    with write_tx() as conn:
        conn.execute("DELETE FROM web_sessions WHERE expires_at < ?", (now,))
        if previous:  # rotate on sign-in and account switch
            conn.execute("UPDATE web_sessions SET revoked_at=? WHERE digest=?", (now, digest(previous)))
        conn.execute("INSERT INTO web_sessions VALUES (?, ?, ?, ?, ?, NULL)",
                     (digest(raw), int(user_id), csrf, now, now + SESSION_TTL))
    return raw, csrf


def session(raw: str) -> dict | None:
    if not raw:
        return None
    row = _one("SELECT * FROM web_sessions WHERE digest=?", (digest(raw),))
    if not row or row["revoked_at"] or row["expires_at"] < time.time():
        return None
    user = get_user(row["user_id"])
    return user and {"user": user, "csrf": row["csrf"]}


def revoke_session(raw: str) -> None:
    if not raw:
        return
    now = time.time()
    with write_tx() as conn:
        row = conn.execute("SELECT user_id FROM web_sessions WHERE digest=?", (digest(raw),)).fetchone()
        conn.execute("UPDATE web_sessions SET revoked_at=? WHERE digest=?", (now, digest(raw)))
        if row:  # sign-out also ends pending review pages
            conn.execute("UPDATE pending_consents SET used_at=? WHERE user_id=? AND used_at IS NULL",
                         (now, row["user_id"]))


def same_origin(request, public_base: str) -> bool:
    """Browsers always send Origin or Sec-Fetch-Site on cross-site writes."""
    site = (request.headers.get("sec-fetch-site") or "").lower()
    if site in ("cross-site", "same-site"):
        return False
    origin = request.headers.get("origin")
    if not origin:
        return True
    if origin == "null":
        # Our own "no-referrer" approval pages post with a null Origin. A cross-site
        # sandbox is already refused above; SameSite=Lax and the CSRF token cover the rest.
        return site in ("same-origin", "")
    host = urllib.parse.urlsplit(origin).netloc.lower()
    allowed = {urllib.parse.urlsplit(public_base).netloc.lower(),
               (request.headers.get("host") or "").lower()}
    return bool(host) and host in allowed


# ── Books a person owns ──────────────────────────────────────────────────────

def owned_docs(owner_key: str) -> dict[str, str]:
    """doc_id -> title for every book currently in this owner's library."""
    conn = auth.get_db()
    try:
        found: dict[str, str] = {}
        if owner_key.startswith("u:"):
            for r in conn.execute("SELECT doc_id, filename FROM user_docs WHERE user_id=?", (int(owner_key[2:]),)):
                found[r["doc_id"]] = r["filename"]
        for r in conn.execute("SELECT sd.doc_id, sd.filename FROM space_docs sd JOIN spaces s ON s.id=sd.space_id "
                              "WHERE s.owner_key=?", (owner_key,)):
            found.setdefault(r["doc_id"], r["filename"])
        for r in conn.execute("SELECT DISTINCT doc_id FROM doc_pages WHERE owner_key=?", (owner_key,)):
            found.setdefault(r["doc_id"], "")
        return found
    finally:
        conn.close()


def space_members(owner_key: str, space_id: str) -> set[str]:
    conn = auth.get_db()
    try:
        return {r[0] for r in conn.execute(
            "SELECT sd.doc_id FROM space_docs sd JOIN spaces s ON s.id=sd.space_id WHERE s.owner_key=? AND s.id=?",
            (owner_key, space_id))}
    finally:
        conn.close()


# ── Grants and tokens ────────────────────────────────────────────────────────

def clean_scopes(requested) -> list[str]:
    if isinstance(requested, str):
        requested = requested.split()
    return [s for s in SCOPES if s in set(requested or ())]


def clean_label(name: str, fallback: str = "Assistant") -> str:
    return re.sub(r"[\x00-\x1f\x7f<>]+", " ", name or "").strip()[:60] or fallback


def create_grant(user_id: int, *, scopes, docs=(), spaces=(), together=(), audience: str, label: str, client_id: str = "",
                 ttl: int = GRANT_TTL) -> str:
    """Selected books only. Workspace choices are expanded to the books in them today."""
    owner = f"u:{int(user_id)}"
    shared: list[str] = []
    if together:                       # an assistant in a shared book gets that book and nothing else
        import together as together_books
        shared, scopes, docs, spaces = together_books.grant_books(user_id, together), (), (), ()
        if not shared:
            raise ApiError("BOOK_UNAVAILABLE")
    mine = owned_docs(owner)
    chosen_spaces = [s for s in dict.fromkeys(spaces) if _one(
        "SELECT 1 FROM spaces WHERE id=? AND owner_key=?", (s, owner))]
    chosen = {d for d in docs if d in mine}
    for space_id in chosen_spaces:
        chosen |= space_members(owner, space_id)
    scope_list = [TOGETHER_SCOPE] if shared else clean_scopes(scopes)
    if not scope_list:
        raise ApiError("INVALID_INPUT", "Choose at least one permission.")
    grant_id, now = "gr_" + secrets.token_hex(10), time.time()
    with write_tx() as conn:
        conn.execute("INSERT INTO agent_grants VALUES (?,?,?,?,?,?,?,?,?,?,NULL,NULL)", (
            grant_id, owner, int(user_id), client_id, clean_label(label), json.dumps(scope_list),
            json.dumps({"docs": sorted(chosen), "spaces": chosen_spaces, **({"together": shared} if shared else {})}),
            audience, now, now + ttl))
        conn.executemany("INSERT INTO together_grants VALUES (?,?)", [(grant_id, b) for b in shared])
    return grant_id


def _mint(conn, grant_id: str, grant_expires: float) -> dict:
    now = time.time()
    access, refresh_tok = "mnfz_at_" + secrets.token_urlsafe(32), "mnfz_rt_" + secrets.token_urlsafe(32)
    access_exp = min(now + ACCESS_TTL, grant_expires)
    conn.execute("INSERT INTO grant_tokens VALUES (?,?,'access',?,NULL)", (digest(access), grant_id, access_exp))
    conn.execute("INSERT INTO grant_tokens VALUES (?,?,'refresh',?,NULL)", (digest(refresh_tok), grant_id, grant_expires))
    scopes = conn.execute("SELECT scopes_json FROM agent_grants WHERE id=?", (grant_id,)).fetchone()[0]
    return {"access_token": access, "refresh_token": refresh_tok, "token_type": "Bearer",
            "expires_in": max(0, int(access_exp - now)), "scope": " ".join(json.loads(scopes))}


def issue_tokens(grant_id: str) -> dict:
    with write_tx() as conn:
        grant = conn.execute("SELECT * FROM agent_grants WHERE id=?", (grant_id,)).fetchone()
        if not grant or grant["revoked_at"] or grant["expires_at"] < time.time():
            raise ApiError("GRANT_EXPIRED")
        return _mint(conn, grant_id, grant["expires_at"])


def refresh(refresh_token: str, audiences=()) -> dict:
    now = time.time()
    with write_tx() as conn:
        row = conn.execute("SELECT * FROM grant_tokens WHERE digest=? AND kind='refresh'",
                           (digest(refresh_token),)).fetchone()
        if not row:
            raise ApiError("GRANT_EXPIRED")
        grant = conn.execute("SELECT * FROM agent_grants WHERE id=?", (row["grant_id"],)).fetchone()
        replayed = bool(row["used_at"])
        if replayed:  # someone else holds this family: end it
            conn.execute("UPDATE agent_grants SET revoked_at=? WHERE id=?", (now, row["grant_id"]))
        elif (grant and not grant["revoked_at"] and grant["expires_at"] > now
              and (not audiences or grant["audience"] in audiences)):
            conn.execute("UPDATE grant_tokens SET used_at=? WHERE digest=?", (now, row["digest"]))
            conn.execute("DELETE FROM grant_tokens WHERE grant_id=? AND kind='access'", (grant["id"],))
            return _mint(conn, grant["id"], grant["expires_at"])
    raise ApiError("GRANT_EXPIRED")


def authenticate(token: str, audiences) -> Principal:
    if token.startswith("mnfz_pat_"):
        raise ApiError("RECONNECT_REQUIRED")
    row = _one("SELECT g.*, t.expires_at AS token_expires, z.paused_at FROM grant_tokens t "
               "JOIN agent_grants g ON g.id=t.grant_id LEFT JOIN grant_pauses z ON z.grant_id=g.id "
               "WHERE t.digest=? AND t.kind='access'", (digest(token),))
    now = time.time()
    if not row or row["revoked_at"] or row["expires_at"] < now or row["token_expires"] < now \
            or row["audience"] not in audiences:
        raise ApiError("GRANT_EXPIRED")
    if row["paused_at"]:
        raise ApiError("PAUSED", "The reader paused this assistant. Try again later.")
    resources = json.loads(row["resources_json"])
    owned = set(owned_docs(row["owner_key"]))
    if now - (row["last_used_at"] or 0) > 600:     # "last used" needs no more precision, and each write costs a commit
        conn = auth.get_db()
        try:
            conn.execute("UPDATE agent_grants SET last_used_at=? WHERE id=?", (now, row["id"]))
            conn.commit()
        finally:
            conn.close()
    return Principal("agent", row["owner_key"], row["user_id"], row["id"], row["label"],
                     frozenset(json.loads(row["scopes_json"])),
                     frozenset(d for d in resources.get("docs", []) if d in owned),
                     frozenset(resources.get("spaces", [])), row["audience"],
                     frozenset(resources.get("together", [])))


def list_grants(owner_key: str) -> list[dict]:
    conn = auth.get_db()
    try:
        rows = conn.execute("SELECT g.*, z.paused_at FROM agent_grants g LEFT JOIN grant_pauses z ON z.grant_id=g.id "
                            "WHERE owner_key=? AND revoked_at IS NULL AND expires_at>? ORDER BY issued_at DESC", (owner_key, time.time())).fetchall()
    finally:
        conn.close()
    titles = owned_docs(owner_key)
    import together as together_books
    shared = {b["id"]: b["title"] for b in together_books.books_of(int(owner_key[2:]))} if owner_key.startswith("u:") else {}
    return [{"id": r["id"], "label": r["label"], "scopes": json.loads(r["scopes_json"]),
             "books": [titles.get(d) or d[:8] for d in json.loads(r["resources_json"]).get("docs", [])]
             + [shared[b] for b in json.loads(r["resources_json"]).get("together", []) if b in shared],
             "issued_at": r["issued_at"], "expires_at": r["expires_at"], "last_used_at": r["last_used_at"],
             "paused": bool(r["paused_at"])}
            for r in rows]


def pause_grant(owner_key: str, grant_id: str, paused: bool) -> bool:
    with write_tx() as conn:
        if not conn.execute("SELECT 1 FROM agent_grants WHERE id=? AND owner_key=? AND revoked_at IS NULL",
                            (grant_id, owner_key)).fetchone():
            return False
        if paused:
            conn.execute("INSERT OR IGNORE INTO grant_pauses VALUES (?,?)", (grant_id, time.time()))
        else:
            conn.execute("DELETE FROM grant_pauses WHERE grant_id=?", (grant_id,))
        return True


def grant_activity(owner_key: str, grant_id: str, limit: int = 20) -> list[dict]:
    """What this assistant added, newest first, with what the reader decided. Reads are not recorded."""
    conn = auth.get_db()
    try:
        marks = conn.execute("SELECT id, kind, doc_id, page_num, quote, review, created_at FROM anchored_notes "
                             "WHERE owner_key=? AND actor_id=? AND actor_kind='agent' AND deleted_at IS NULL "
                             "ORDER BY created_at DESC LIMIT ?", (owner_key, grant_id, limit)).fetchall()
        ideas = conn.execute("SELECT p.id, p.payload_json, p.created_at, COALESCE(n.status, e.status, p.review) AS review "
                             "FROM kg_proposals p LEFT JOIN kg_entities n ON n.id=p.target_id AND n.owner_key=p.owner_key "
                             "LEFT JOIN kg_edges e ON e.id=p.target_id AND e.owner_key=p.owner_key "
                             "WHERE p.owner_key=? AND p.actor_id=? ORDER BY p.created_at DESC LIMIT ?",
                             (owner_key, grant_id, limit)).fetchall()
    finally:
        conn.close()
    titles = owned_docs(owner_key)
    out = [{"kind": "answer" if r["kind"] == "answer" else "mark", "id": r["id"], "doc_id": r["doc_id"], "book": titles.get(r["doc_id"], ""),
            "available": r["doc_id"] in titles, "page": r["page_num"], "text": (r["quote"] or "")[:160],
            "review": r["review"], "at": r["created_at"]} for r in marks]
    for r in ideas:
        data = json.loads(r["payload_json"])
        name = data.get("name") or data.get("evidence_text") or ""
        out.append({"kind": "idea", "id": r["id"], "text": str(name)[:160], "review": r["review"], "at": r["created_at"]})
    return sorted(out, key=lambda x: x["at"], reverse=True)[:limit]


def revoke_grant(owner_key: str, grant_id: str) -> bool:
    with write_tx() as conn:
        cur = conn.execute("UPDATE agent_grants SET revoked_at=? WHERE id=? AND owner_key=? AND revoked_at IS NULL",
                           (time.time(), grant_id, owner_key))
        if cur.rowcount:
            conn.execute("DELETE FROM grant_tokens WHERE grant_id=?", (grant_id,))
        return cur.rowcount > 0


# ── Pending approval requests and authorization codes ────────────────────────

def create_pending(kind: str, payload: dict, browser: str) -> str:
    handle = secrets.token_urlsafe(24)
    now = time.time()
    with write_tx() as conn:
        conn.execute("DELETE FROM pending_consents WHERE expires_at < ?", (now,))
        conn.execute("INSERT INTO pending_consents VALUES (?,?,?,0,?,?,?,NULL)", (
            digest(handle), kind, digest(browser), json.dumps(payload), secrets.token_urlsafe(24), now + PENDING_TTL))
    return handle


def bind_pending(handle: str, browser: str, user_id: int) -> dict:
    """Show a pending request to the signed-in reader who started it in this browser."""
    with write_tx() as conn:
        row = conn.execute("SELECT * FROM pending_consents WHERE digest=?", (digest(handle),)).fetchone()
        if not row or row["used_at"] or row["expires_at"] < time.time() or row["browser"] != digest(browser):
            raise ApiError("NOT_FOUND", "This approval request expired. Start again from your assistant.")
        conn.execute("UPDATE pending_consents SET user_id=? WHERE digest=?", (int(user_id), row["digest"]))
        return {**json.loads(row["payload_json"]), "_kind": row["kind"], "_csrf": row["csrf"]}


def consume_pending(handle: str, browser: str, user_id: int, csrf: str) -> dict:
    with write_tx() as conn:
        row = conn.execute("SELECT * FROM pending_consents WHERE digest=?", (digest(handle),)).fetchone()
        if not row or row["used_at"] or row["expires_at"] < time.time() or row["browser"] != digest(browser):
            raise ApiError("NOT_FOUND", "This approval request expired. Start again from your assistant.")
        if not csrf or not secrets.compare_digest(csrf.encode(), row["csrf"].encode()):
            raise ApiError("CROSS_SITE")
        if row["user_id"] != int(user_id):
            raise ApiError("ACCOUNT_CHANGED")
        conn.execute("UPDATE pending_consents SET used_at=? WHERE digest=?", (time.time(), row["digest"]))
        return {**json.loads(row["payload_json"]), "_kind": row["kind"]}


def create_code(payload: dict) -> str:
    code = "mnfz_code_" + secrets.token_urlsafe(24)
    now = time.time()
    with write_tx() as conn:
        conn.execute("DELETE FROM auth_codes WHERE expires_at < ?", (now,))
        conn.execute("INSERT INTO auth_codes VALUES (?,?,?,NULL)", (digest(code), json.dumps(payload), now + CODE_TTL))
    return code


def exchange_code(code: str, client_id: str, redirect_uri: str, verifier: str, resource: str) -> dict:
    """One use, consumed and issued in one transaction. A wrong guess burns the code."""
    now = time.time()
    with write_tx() as conn:
        row = conn.execute("SELECT * FROM auth_codes WHERE digest=?", (digest(code),)).fetchone()
        claimed = row and not row["used_at"] and row["expires_at"] >= now
        if row:
            conn.execute("UPDATE auth_codes SET used_at=? WHERE digest=?", (now, row["digest"]))
    if not claimed:
        raise ValueError("Invalid, expired or already-used authorization code.")
    data = json.loads(row["payload_json"])
    challenge = base64.urlsafe_b64encode(hashlib.sha256((verifier or "").encode("utf-8")).digest()).rstrip(b"=")
    if not verifier or not secrets.compare_digest(challenge, data["code_challenge"].encode()):
        raise ValueError("PKCE code_verifier failed S256 verification.")
    if client_id != data["client_id"]:
        raise ValueError("client_id mismatch.")
    if redirect_uri != data["redirect_uri"]:
        raise ValueError("redirect_uri mismatch.")
    if resource and resource.rstrip("/") != data["resource"]:
        raise ValueError("resource mismatch.")
    grant_id = create_grant(data["user_id"], scopes=data["scopes"], docs=data["docs"], spaces=data["spaces"],
                            together=data.get("together", ()),
                            audience=data["resource"], label=data["label"], client_id=client_id)
    return issue_tokens(grant_id)


# ── Device pairing (RFC 8628 polling behaviour) ──────────────────────────────

def normalize_user_code(raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", raw or "").upper()
    if clean.startswith("MNFZ"):
        clean = clean[4:]
    return f"MNFZ-{clean[:8]}" if clean else ""


def pair_start(agent_name: str, scopes, originator: str) -> dict:
    rate_limit(f"pair:{originator}", 5, 600)
    rate_limit("pair:*", 200, 600)
    device, now = "mnfz_dev_" + secrets.token_urlsafe(32), time.time()
    wanted = clean_scopes(scopes) or ["books:read"]
    name = clean_label(agent_name, "Assistant")
    with write_tx() as conn:
        conn.execute("DELETE FROM pairings WHERE expires_at < ?", (now,))
        while True:
            code = "MNFZ-" + "".join(secrets.choice(_PAIR_ALPHABET) for _ in range(6))
            if not conn.execute("SELECT 1 FROM pairings WHERE user_code=?", (code,)).fetchone():
                break
        conn.execute("INSERT INTO pairings VALUES (?,?,?,?,'pending','',5,0,?,?)",
                     (digest(device), code, name, json.dumps(wanted), now, now + PAIR_TTL))
    return {"device_code": device, "user_code": code, "agent_name": name, "scopes": wanted,
            "expires_in": PAIR_TTL, "interval": 5}


def pairing_by_code(user_code: str) -> dict | None:
    row = _one("SELECT * FROM pairings WHERE user_code=?", (normalize_user_code(user_code),))
    if not row or row["expires_at"] < time.time() or row["status"] != "pending":
        return None
    return {"user_code": row["user_code"], "agent_name": row["agent_name"], "created_at": row["created_at"],
            "scopes": json.loads(row["scopes_json"])}


def pair_decide(user_code: str, user_id: int, allow: bool, *, scopes=(), docs=(), spaces=(),
                together=(), audience: str = "") -> bool:
    pending = pairing_by_code(user_code)
    if not pending:
        return False
    grant_id = ""
    if allow:
        grant_id = create_grant(user_id, scopes=scopes, docs=docs, spaces=spaces, together=together, audience=audience,
                                label=pending["agent_name"], client_id="pairing")
    with write_tx() as conn:
        cur = conn.execute("UPDATE pairings SET status=?, grant_id=? WHERE user_code=? AND status='pending'",
                           ("approved" if allow else "denied", grant_id, pending["user_code"]))
        won = cur.rowcount == 1
        if not won and grant_id:
            conn.execute("UPDATE agent_grants SET revoked_at=? WHERE id=?", (time.time(), grant_id))
    return won


def pair_poll(device_code: str) -> dict:
    now = time.time()
    expired = {"status": "expired", "error": "Invalid, expired or already completed pairing."}
    with write_tx() as conn:
        row = conn.execute("SELECT * FROM pairings WHERE device_digest=?", (digest(device_code),)).fetchone()
        if not row or row["expires_at"] < now:
            return expired
        if row["status"] == "pending":
            interval = row["interval_s"]
            slow = row["last_poll"] and now - row["last_poll"] < interval - 0.5
            interval += 5 if slow else 0
            conn.execute("UPDATE pairings SET last_poll=?, interval_s=? WHERE device_digest=?",
                         (now, interval, row["device_digest"]))
            return {"status": "slow_down" if slow else "authorization_pending", "interval": interval}
        conn.execute("DELETE FROM pairings WHERE device_digest=?", (row["device_digest"],))
        status, grant_id, name = row["status"], row["grant_id"], row["agent_name"]
    if status == "denied":
        return {"status": "access_denied", "error": "The reader declined the connection."}
    try:
        return {"status": "approved", "agent_name": name, **issue_tokens(grant_id)}
    except ApiError:
        return expired
