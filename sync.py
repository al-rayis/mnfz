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


def _import_lines(text: str) -> list[str]:
    """One candidate per line. A structured payload is rewritten as the same plain lines."""
    import json
    import re
    raw = (text or "").strip()
    found = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw)
    blob = found.group(1) if found else raw if raw.startswith("{") else ""
    try:
        data = json.loads(blob) if blob else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return [line.strip() for line in raw.splitlines()[:200] if line.strip()]
    one = lambda v: " ".join(str(v or "").split())
    page = lambda item: f" (p. {item['page']})" if str(item.get("page") or "").isdigit() else ""
    lines = [f"- [{one(e.get('type') or e.get('entity_type') or 'Concept')}] {one(e['name'])}: "
             f"{one(e.get('summary'))}{page(e)}" for e in data.get("entities", [])[:50]
             if isinstance(e, dict) and e.get("name")]
    lines += [f"- {one(r.get('from') or r.get('from_entity'))} -> {one(r.get('relation') or r.get('relation_type'))} -> "
              f"{one(r.get('to') or r.get('to_entity'))}" for r in data.get("relations", data.get("edges", []))[:50]
              if isinstance(r, dict)]
    lines += [f"- Note (p. {int(n['page']) if str(n.get('page', '')).isdigit() else 1}): {one(n['text'])}"
              for n in data.get("notes", [])[:30] if isinstance(n, dict) and n.get("text")]
    return lines


def preview_import(owner: str, text: str, doc_id: str = "", space_id: str = "") -> dict:
    """Read the pasted reply without saving anything."""
    import hashlib
    import auth
    ont = auth.get_kg_ontology(owner, space_id=space_id)
    rows, unmatched = [], []
    for number, line in enumerate(_import_lines(text)):
        if line.startswith("#") or line.startswith("---"):
            continue
        note, edge, idea = auth._IMP_NOTE_RE.match(line), auth._IMP_EDGE_RE.match(line), auth._IMP_ENTITY_RE.match(line)
        if note:
            rows.append({"key": number, "type": "note", "text": note.group(3).strip(), "needs_passage": True,
                         "problem": "" if doc_id else "choose_book"})
        elif edge:
            ok = auth._resolve_valid_relation_type(ont, edge.group(2))
            rows.append({"key": number, "type": "connection", "text": line.lstrip("-*• "),
                         "problem": "" if ok else "unknown_connection"})
        elif idea:
            kind = auth._resolve_valid_entity_type(ont, idea.group(1).strip())
            name = idea.group(2).strip()
            duplicate = bool(auth.query_kg_subgraph(owner, query=name, space_id=space_id).get("seed_ids"))
            rows.append({"key": number, "type": "idea", "text": line.lstrip("-*• "), "duplicate": duplicate,
                         "cited": bool(auth._IMP_PAGE_TRAIL_RE.search(line)) and bool(doc_id),
                         "problem": "" if kind else "unknown_category"})
        else:
            unmatched.append(line[:200])
    digest = hashlib.sha256(f"{owner}|{doc_id}|{space_id}|{text}".encode("utf-8")).hexdigest()
    return {"ok": True, "rows": rows[:60], "unmatched": unmatched[:20], "digest": digest}


def confirm_import(owner: str, text: str, digest: str, selected: list, doc_id: str = "", space_id: str = "",
                   source_agent: str = "Pasted reply") -> dict:
    """Save only the rows the reader ticked, after re-reading the same text for the same owner."""
    import uuid
    import auth
    from errors import ApiError
    fresh = preview_import(owner, text, doc_id, space_id)
    if fresh["digest"] != digest:
        raise ApiError("REV_CONFLICT", "The text or book changed. Preview it again.")
    lines = _import_lines(text)
    chosen = {r["key"]: r for r in fresh["rows"] if r["key"] in set(selected or []) and not r["problem"]}
    knowledge = "\n".join(lines[k] for k, r in sorted(chosen.items()) if r["type"] != "note")
    result = {"ok": True, "entities_added": 0, "entities_merged": 0, "relations_added": 0, "skipped": []}
    if knowledge:
        result = auth.import_mnjm_text(owner, knowledge, source_agent=source_agent, space_id=space_id, doc_id=doc_id)
    waiting = 0
    for key, row in chosen.items():
        if row["type"] != "note":
            continue
        note = auth._IMP_NOTE_RE.match(lines[key])
        page = int((note.group(1) or note.group(2)).translate(auth._AR_DIGITS))
        saved, _ = auth.upsert_anchored_note(owner, doc_id, page=page, text=row["text"], source="agent",
                                             space_id=space_id, note_id=f"sn_draft_{uuid.uuid4().hex[:12]}")
        conn = auth.get_db()
        conn.execute("UPDATE anchored_notes SET anchor_state='needs_selection' WHERE id=? AND owner_key=?",
                     (saved["id"], owner))
        conn.commit()
        conn.close()
        waiting += 1
    return {**result, "notes_added": waiting, "notes_needing_passage": waiting}


def hide_from_connection(owner: str, user_id: int, grant_id: str) -> int:
    import auth
    conn = auth.get_db()
    try:
        ids = [r[0] for r in conn.execute("SELECT id FROM anchored_notes WHERE owner_key=? AND actor_id=? AND "
                                          "actor_kind='agent' AND deleted_at IS NULL AND review!='hidden'",
                                          (owner, grant_id))]
    finally:
        conn.close()
    for note_id in ids:
        review_note(owner, user_id, note_id, "hide")
    return len(ids)


def anchor_reader_notes(owner: str, doc_id: str, page_budget: int = 40) -> int:
    """Give the reader's word-range notes exact geometry from the saved PDF. Never guesses a passage."""
    import json
    import agent_tools
    import anchors
    import auth
    from errors import ApiError
    conn = auth.get_db()
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, page_num, start_idx, end_idx, quote FROM anchored_notes WHERE owner_key=? AND doc_id=? "
            "AND actor_kind!='agent' AND deleted_at IS NULL AND anchor_state='legacy' AND start_idx IS NOT NULL "
            "ORDER BY page_num, start_idx", (owner, doc_id))]
    finally:
        conn.close()
    done, pages = 0, {}
    for row in rows:
        page = row["page_num"]
        if page not in pages:
            if len(pages) >= page_budget:
                continue
            try:
                pages[page] = agent_tools.pdf_page(owner, doc_id, page)
            except ApiError as error:
                if error.code != "PAGE_OUT_OF_RANGE":
                    return done       # book not saved to the account yet: try again later
                pages[page] = None
        data, fields = pages[page], {"anchor_state": "needs_selection"}
        start, end = row["start_idx"], row["end_idx"] if row["end_idx"] is not None else row["start_idx"]
        if data and 0 <= start <= end < len(data["words"]):
            full = anchors.excerpt(data["words"], start, end, limit=10_000)
            if "".join(full.split()).startswith("".join((row["quote"] or "").rstrip("…").split())):
                try:
                    geometry = anchors.geometry_for_range(data, start, end)
                    fields = {"anchor_state": "resolved", "anchor_v": anchors.ANCHOR_VERSION,
                              "page_fp": data["page_fp"], "quote": full[:600], "end_idx": end,
                              **{f"{k}_json": json.dumps(v) for k, v in geometry.items()}}
                except ApiError:
                    pass
        conn = auth.get_db()
        conn.execute(f"UPDATE anchored_notes SET {', '.join(k + '=?' for k in fields)} WHERE id=? AND owner_key=?",
                     (*fields.values(), row["id"], owner))
        conn.commit()
        conn.close()
        done += 1
    return done
