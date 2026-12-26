"""Owner-scoped change log, reader-side note writes and synchronization (plan section 6)."""
from __future__ import annotations

import time


KEEP_CHANGES = 1000


def record_change(conn, owner: str, kind: str, object_id: str, doc_id: str = "", rev: int = 1,
                  action: str = "upsert") -> int:
    """Call inside the same transaction as the write it describes."""
    seq = conn.execute(
        "INSERT INTO owner_changes (owner_key, kind, object_id, doc_id, rev, action, at) VALUES (?,?,?,?,?,?,?)",
        (owner, kind, object_id, doc_id, rev, action, time.time())).lastrowid
    conn.execute("DELETE FROM owner_changes WHERE owner_key=? AND seq <= ("
                 "SELECT seq FROM owner_changes WHERE owner_key=? ORDER BY seq DESC LIMIT 1 OFFSET ?)",
                 (owner, owner, KEEP_CHANGES))
    return seq


def note_changed(owner: str, note_id: str, doc_id: str, action: str = "upsert", rev: int = 1) -> int:
    import identity
    with identity.write_tx() as conn:
        return record_change(conn, owner, "note", note_id, doc_id, rev, action)


def changes(owner: str, after: int = 0, limit: int = 100) -> dict:
    import auth
    limit = max(1, min(100, limit))
    conn = auth.get_db()
    try:
        oldest, newest = conn.execute("SELECT MIN(seq), MAX(seq) FROM owner_changes WHERE owner_key=?",
                                      (owner,)).fetchone()
        rows = conn.execute("SELECT seq, kind, object_id, doc_id, rev, action FROM owner_changes "
                            "WHERE owner_key=? AND seq>? ORDER BY seq LIMIT ?", (owner, after, limit + 1)).fetchall()
    finally:
        conn.close()
    # A cursor older than what we still keep means the client must take a fresh snapshot.
    expired = bool(after and oldest and after < oldest - 1)
    items = [dict(r) for r in rows[:limit]]
    return {"ok": True, "changes": items, "cursor": items[-1]["seq"] if items else (newest or after or 0),
            "more": len(rows) > limit, "snapshot_required": expired}


_REVIEW = {"verify": "verified", "hide": "hidden", "restore": "proposed", "dismiss": "dismissed"}


def review_note(owner: str, user_id: int, note_id: str, action: str, text: str = "") -> dict:
    """Only the reader verifies, hides or replaces a suggestion. The original attribution never changes."""
    import identity
    from errors import ApiError
    with identity.write_tx() as conn:
        row = conn.execute("SELECT * FROM anchored_notes WHERE id=? AND owner_key=? AND deleted_at IS NULL "
                           "AND actor_kind='agent'", (note_id, owner)).fetchone()
        if not row:
            raise ApiError("NOT_FOUND")
        now, rev, copy_id = time.time(), row["rev"] + 1, ""
        if action == "edit":
            if not text.strip() or len(text) > 4000:
                raise ApiError("INVALID_INPUT", "Write the note first.")
            existing = conn.execute("SELECT id FROM anchored_notes WHERE owner_key=? AND parent_id=? "
                                    "AND deleted_at IS NULL", (owner, note_id)).fetchone()
            copy_id = existing["id"] if existing else f"sn_copy_{int(now * 1000)}_{note_id[-8:]}"
            if existing:
                conn.execute("UPDATE anchored_notes SET text=?, rev=rev+1, updated_at=? WHERE id=?",
                             (text.strip(), now, copy_id))
            else:
                fields = dict(row)
                fields.update(id=copy_id, text=text.strip(), actor_kind="reader", actor_id=owner, actor_label="",
                              source="user", layer_id="highlights", parent_id=note_id, review="unreviewed",
                              kind="note" if row["kind"] == "highlight" else row["kind"], rev=1,
                              created_at=now, updated_at=now)
                conn.execute(f"INSERT INTO anchored_notes ({','.join(fields)}) VALUES ({','.join('?' * len(fields))})",
                             tuple(fields.values()))
            record_change(conn, owner, "note", copy_id, row["doc_id"])
            state = "hidden"
        else:
            state = _REVIEW.get(action)
            if not state:
                raise ApiError("INVALID_INPUT", "Unknown action.")
        conn.execute("UPDATE anchored_notes SET review=?, rev=?, updated_at=? WHERE id=?", (state, rev, now, note_id))
        conn.execute("INSERT INTO annotation_reviews VALUES (?,?,?,?,?,?)", (owner, note_id, action, now, user_id, rev))
        seq = record_change(conn, owner, "note", note_id, row["doc_id"], rev)
    return {"ok": True, "id": note_id, "rev": rev, "review": state, "change_seq": seq, "copy_id": copy_id}
