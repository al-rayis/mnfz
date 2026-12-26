#!/usr/bin/env python3
"""Zero-dependency CLI bridge connecting Hermes Agent (WhatsApp / Telegram / CLI) to Mnfz."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def _cfg() -> tuple[str, str]:
    base = (os.environ.get("MNFZ_BASE_URL") or "https://mnfz.tech").rstrip("/")
    token = (os.environ.get("MNFZ_API_TOKEN") or "").strip()
    if not token:
        sys.stderr.write("Error: MNFZ_API_TOKEN is not set. Generate one in Mnfz -> Mnfz Agent -> Connect WhatsApp.\n")
        sys.exit(2)
    return base, token


def _req(method: str, path: str, body: dict | None = None, params: dict | None = None) -> dict:
    base, token = _cfg()
    url = f"{base}{path}"
    if params:
        qs = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None and v != ""})
        if qs:
            url += f"?{qs}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "MnfzHermesSkill/1.0",
    }
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        sys.stderr.write(f"HTTP {exc.code}: {err_body}\n")
        sys.exit(1)
    except Exception as exc:
        sys.stderr.write(f"Request error: {exc}\n")
        sys.exit(1)


def _abs_link(deep_link: str) -> str:
    base, _ = _cfg()
    if not deep_link:
        return ""
    if deep_link.startswith("http://") or deep_link.startswith("https://"):
        return deep_link
    return f"{base}{deep_link}"


def main() -> None:
    p = argparse.ArgumentParser(description="Mnfz Agent CLI for Hermes / WhatsApp")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-spaces", help="List all Mnfz Agent workspaces")

    sp_get = sub.add_parser("get-space", help="Get workspace documents and notes")
    sp_get.add_argument("space_id")

    sp_search = sub.add_parser("search", help="Search PDFs and notes inside a workspace")
    sp_search.add_argument("space_id")
    sp_search.add_argument("query")
    sp_search.add_argument("--limit", type=int, default=10)

    sp_pages = sub.add_parser("read-pages", help="Read extracted text of PDF pages")
    sp_pages.add_argument("doc_id")
    sp_pages.add_argument("--start", type=int, default=1)
    sp_pages.add_argument("--end", type=int, default=5)

    sp_ch = sub.add_parser("chapters", help="List extracted chapters / TOC for a PDF")
    sp_ch.add_argument("doc_id")

    sp_add = sub.add_parser("add-note", help="Pin a sticky note onto a PDF page or chapter")
    sp_add.add_argument("--doc", required=True, help="Document ID")
    sp_add.add_argument("--space", default="", help="Optional Workspace ID")
    sp_add.add_argument("--page", type=int, default=None, help="Explicit page number")
    sp_add.add_argument("--chapter", default="", help="Chapter/section hint (e.g. 'Chapter 6' or 'الفصل السادس')")
    sp_add.add_argument("--text", required=True, help="Note text")
    sp_add.add_argument("--quote", default="", help="Optional excerpt quote")
    sp_add.add_argument("--tag", default="", help="Optional PhD lens: claim, evidence, critique, question, method")
    sp_add.add_argument("--source", default="hermes", choices=["hermes", "voice_note", "agent", "user"])

    sp_notes = sub.add_parser("list-notes", help="List anchored notes")
    sp_notes.add_argument("--doc", default="")
    sp_notes.add_argument("--space", default="")

    args = p.parse_args()

    if args.cmd == "list-spaces":
        out = _req("GET", "/api/spaces")
    elif args.cmd == "get-space":
        out = _req("GET", f"/api/spaces/{urllib.parse.quote(args.space_id)}")
        for n in (out.get("space") or {}).get("notes") or []:
            n["url"] = _abs_link(n.get("deep_link", ""))
    elif args.cmd == "search":
        out = _req("GET", f"/api/spaces/{urllib.parse.quote(args.space_id)}/search",
                   params={"q": args.query, "limit": args.limit})
        for h in out.get("hits") or []:
            h["url"] = _abs_link(h.get("deep_link", ""))
    elif args.cmd == "read-pages":
        out = _req("GET", f"/api/docs/{urllib.parse.quote(args.doc_id)}/pages",
                   params={"start": args.start, "end": args.end})
    elif args.cmd == "chapters":
        out = _req("GET", f"/api/docs/{urllib.parse.quote(args.doc_id)}/chapters")
    elif args.cmd == "add-note":
        payload = {
            "doc_id": args.doc,
            "space_id": args.space,
            "page": args.page,
            "chapter_hint": args.chapter,
            "text": args.text,
            "quote": args.quote,
            "tag": args.tag,
            "source": args.source,
        }
        out = _req("POST", "/api/notes", body=payload)
        out["url"] = _abs_link(out.get("deep_link", ""))
    elif args.cmd == "list-notes":
        out = _req("GET", "/api/notes", params={"doc_id": args.doc, "space_id": args.space})
        for n in out.get("notes") or []:
            n["url"] = _abs_link(n.get("deep_link", ""))
    else:
        out = {}

    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
