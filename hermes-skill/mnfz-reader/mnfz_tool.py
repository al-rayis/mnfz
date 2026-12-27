#!/usr/bin/env python3
"""Zero-dependency bridge from Hermes Agent to Mnfz, using private device pairing.

Credentials live only in ~/.config/mnfz/connection.json (mode 0600). They are never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
import uuid

BASE = (os.environ.get("MNFZ_BASE_URL") or "https://mnfz.app").rstrip("/")
KNOWN = {BASE, "https://mnfz.tech"} if BASE == "https://mnfz.app" else {BASE}  # a connection made at the former address still works
STORE = pathlib.Path(os.environ.get("MNFZ_CONNECTION_FILE") or pathlib.Path.home() / ".config/mnfz/connection.json")
SCOPES = ["books:read", "notes:read", "annotations:suggest", "mnjm:read", "mnjm:suggest"]


def _load() -> dict:
    try:
        return json.loads(STORE.read_text())
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = os.open(STORE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w") as f:
        json.dump(data, f)


def _post(path: str, body: dict, token: str = "") -> tuple[int, dict]:
    headers = {"Content-Type": "application/json", "User-Agent": "MnfzHermesSkill/2.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read() or b"{}")
        except ValueError:
            return error.code, {"error": "Request failed."}


def _show(value: dict, code: int = 0) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))
    sys.exit(code)


def pair() -> None:
    status, data = _post("/api/agent/pair/start", {"agent_name": "Hermes", "scopes": SCOPES})
    if status != 200:
        _show(data, 1)
    _save({"base": BASE, "device_code": data["device_code"]})
    _show({"open_this_link": data["verification_url"], "matching_code": data["user_code"],
           "next": "After the reader presses Allow, run: mnfz_tool.py finish"})


def finish() -> None:
    saved = _load()
    status, data = _post("/api/agent/pair/poll", {"device_code": saved.get("device_code", "")})
    if status != 200:
        _show({"status": data.get("status"), "error": data.get("error")}, 1)
    _save({"base": BASE, "access_token": data["access_token"], "refresh_token": data["refresh_token"]})
    _show({"status": "connected"})


def call(name: str, arguments: dict) -> None:
    saved = _load()
    if saved.get("base") not in KNOWN or not saved.get("access_token"):
        _show({"error": "Not connected. Run: mnfz_tool.py pair"}, 2)
    status, data = _post(f"/api/agent/tools/{name}", arguments, saved["access_token"])
    if status == 401:  # one rotation, then ask the reader to reconnect
        renewed, fresh = _post("/oauth/token", {"grant_type": "refresh_token",
                                                "refresh_token": saved.get("refresh_token", "")})
        if renewed == 200:
            _save({"base": BASE, "access_token": fresh["access_token"], "refresh_token": fresh["refresh_token"]})
            status, data = _post(f"/api/agent/tools/{name}", arguments, fresh["access_token"])
    _show(data, 0 if status == 200 else 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pair")
    sub.add_parser("finish")
    sub.add_parser("list-spaces")
    sub.add_parser("get-space").add_argument("space_id")
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--space", default="")
    read = sub.add_parser("read-pages")
    read.add_argument("doc_id")
    read.add_argument("--start", type=int, default=1)
    read.add_argument("--end", type=int)
    sub.add_parser("chapters").add_argument("doc_id")
    add = sub.add_parser("add-note")
    for flag in ("--doc", "--quote", "--text", "--reason"):
        add.add_argument(flag, required=True)
    add.add_argument("--page", type=int, required=True)
    add.add_argument("--purpose", default="question",
                     choices=["claim", "evidence", "question", "definition", "critique", "link"])
    add.add_argument("--before", default="")
    add.add_argument("--after", default="")
    add.add_argument("--request-id", default="", help="reuse to retry the same save")
    sub.add_parser("list-notes").add_argument("doc_id")
    visit = sub.add_parser("visit-notes", help="the reader's own notes and highlights, waiting ones first")
    visit.add_argument("doc_id")
    visit.add_argument("--page", type=int)
    visit.add_argument("--all", action="store_true", help="include notes that already have an answer")
    visit.add_argument("--cursor", type=int, default=0)
    answer = sub.add_parser("answer-note", help="reply under one of the reader's notes")
    for flag in ("--doc", "--note", "--text"):
        answer.add_argument(flag, required=True)
    answer.add_argument("--link", action="append", default=[], metavar="JSON",
                        help='repeat: {"title","url","kind","why","group"}')
    answer.add_argument("--request-id", default="", help="reuse to retry the same save")
    args = parser.parse_args()

    if args.cmd == "pair":
        pair()
    elif args.cmd == "finish":
        finish()
    elif args.cmd == "list-spaces":
        call("mnfz_list_workspaces", {})
    elif args.cmd == "get-space":
        call("mnfz_get_workspace", {"space_id": args.space_id})
    elif args.cmd == "search":
        call("mnfz_search_knowledge", {"query": args.query, **({"space_id": args.space} if args.space else {})})
    elif args.cmd == "read-pages":
        call("mnfz_read_pdf_pages", {"doc_id": args.doc_id, "start_page": args.start,
                                     "end_page": args.end or args.start})
    elif args.cmd == "chapters":
        call("mnfz_get_chapters", {"doc_id": args.doc_id})
    elif args.cmd == "add-note":
        passage = {"doc_id": args.doc, "page": args.page, "quote": args.quote}
        passage.update({k: v for k, v in (("before", args.before), ("after", args.after)) if v})
        call("mnfz_pin_note", {"request_id": args.request_id or str(uuid.uuid4()), "purpose": args.purpose,
                               "reason": args.reason, "text": args.text, "passage": passage})
    elif args.cmd == "visit-notes":
        call("mnfz_read_notes", {"doc_id": args.doc_id, "cursor": args.cursor, "show": "all" if args.all else "waiting",
                                 **({"page": args.page} if args.page else {})})
    elif args.cmd == "answer-note":
        try:
            links = [json.loads(value) for value in args.link]
        except ValueError:
            _show({"error": "--link needs one JSON object"}, 2)
        call("mnfz_answer_note", {"request_id": args.request_id or str(uuid.uuid4()), "doc_id": args.doc,
                                  "note_id": args.note, "text": args.text, "resources": links})
    else:
        call("mnfz_list_notes", {"doc_id": args.doc_id})


if __name__ == "__main__":
    main()
