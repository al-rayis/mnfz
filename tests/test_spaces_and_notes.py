"""Tests for Phase 1: Research Spaces, PDF TOC/chapter resolution, synced anchored notes, and deep links."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

import fitz  # PyMuPDF
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import auth  # noqa: E402
import app as mnfz_app  # noqa: E402


def _make_thesis_pdf_with_toc() -> bytes:
    """Create a 7-page PDF with an embedded TOC containing English & Arabic chapters."""
    doc = fitz.open()
    titles = [
        (1, "Chapter 1: Introduction", 1),
        (1, "Chapter 2: Literature Review", 2),
        (1, "Chapter 3: Methodology", 3),
        (1, "Chapter 4: Microservice Composition", 4),
        (1, "Chapter 5: Semantic Data Fusion", 5),
        (1, "Chapter 6: GeoReason and ORAFT", 6),
        (1, "Chapter 7: Answers to Research Questions", 7),
    ]
    for _, title, pno in titles:
        page = doc.new_page(width=595, height=842)
        page.insert_text((60, 90), title, fontsize=16)
        page.insert_text((60, 140), f"Body paragraph for {title} on page {pno}.", fontsize=11)
    doc.set_toc(titles)
    data = doc.tobytes()
    doc.close()
    return data


def _make_heading_only_pdf() -> bytes:
    """Create a 3-page PDF without an embedded TOC, relying on fallback heading detection."""
    doc = fitz.open()
    for pno, heading in [(1, "Chapter 1 Overview"), (2, "Chapter 2 Experiments"), (3, "Chapter 3 Discussion")]:
        page = doc.new_page(width=595, height=842)
        page.insert_text((60, 80), heading, fontsize=18)
        page.insert_text((60, 140), "Standard body sentence written in eleven point font.", fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


class TestSpacesAndSyncedNotes(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = auth.DB_PATH
        auth.DB_PATH = os.path.join(self._tmp.name, "test_spaces.db")
        auth.init_db()
        self.client = TestClient(mnfz_app.app)
        self.other_client = TestClient(mnfz_app.app)

    def tearDown(self):
        auth.DB_PATH = self._old_db
        self._tmp.cleanup()

    def test_extract_returns_toc_and_fallback_chapters(self):
        # 1. PDF with embedded TOC
        pdf_toc = _make_thesis_pdf_with_toc()
        r = self.client.post("/extract", files={"file": ("thesis.pdf", pdf_toc, "application/pdf")})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["total_pages"], 7)
        chapters = body.get("chapters") or []
        self.assertGreaterEqual(len(chapters), 7)
        ch6 = next(c for c in chapters if "Chapter 6" in c["title"])
        self.assertEqual(ch6["page"], 6)

        # 2. PDF without embedded TOC (fallback heading scan)
        pdf_head = _make_heading_only_pdf()
        r2 = self.client.post("/extract", files={"file": ("no_toc.pdf", pdf_head, "application/pdf")})
        self.assertEqual(r2.status_code, 200)
        chapters2 = r2.json().get("chapters") or []
        self.assertTrue(any("Chapter 2" in c["title"] and c["page"] == 2 for c in chapters2))

    def test_chapter_resolution_en_and_ar(self):
        owner = "u:test_ch"
        doc_id = "doc_thesis_1"
        auth.save_doc_chapters(owner, doc_id, [
            {"title": "Chapter 1: Intro", "page": 1, "level": 1},
            {"title": "Chapter 6: GeoReason and ORAFT", "page": 182, "level": 1},
            {"title": "7.3 Answers to the research questions", "page": 204, "level": 2},
            {"title": "الفصل السادس: المنهجية والنتائج", "page": 95, "level": 1},
        ])
        self.assertEqual(auth.resolve_chapter_to_page(owner, doc_id, "Chapter 6")[0], 182)
        self.assertEqual(auth.resolve_chapter_to_page(owner, doc_id, "chapter six")[0], 182)
        self.assertEqual(auth.resolve_chapter_to_page(owner, doc_id, "7.3 Answers")[0], 204)
        self.assertEqual(auth.resolve_chapter_to_page(owner, doc_id, "الفصل 6")[0], 95)
        self.assertEqual(auth.resolve_chapter_to_page(owner, doc_id, "الفصل السادس")[0], 95)

    def test_spaces_crud_chapter_note_pinning_deep_link_and_isolation(self):
        # Upload thesis PDF to establish session + chapters
        pdf_toc = _make_thesis_pdf_with_toc()
        ext = self.client.post("/extract", files={"file": ("thesis.pdf", pdf_toc, "application/pdf")})
        self.assertEqual(ext.status_code, 200)
        doc_id = ext.json()["doc_id"]

        # Create a Space
        cr = self.client.post("/api/spaces", json={
            "name": "PhD Thesis",
            "description": "Chapters 1-7 and defense prep",
            "color": "#1a73e8",
        })
        self.assertEqual(cr.status_code, 200)
        space_id = cr.json()["space"]["id"]

        # Attach PDF to Space
        att = self.client.post(f"/api/spaces/{space_id}/docs", json={
            "doc_id": doc_id,
            "server_doc_id": doc_id,
            "filename": "thesis.pdf",
            "total_pages": 7,
        })
        self.assertEqual(att.status_code, 200)

        # Pin an agent note to "Chapter 6" WITHOUT specifying page -> resolves to page 6!
        pin = self.client.post("/api/notes", json={
            "doc_id": doc_id,
            "space_id": space_id,
            "chapter_hint": "Chapter 6",
            "text": "Compare ORAFT governance against baseline.",
            "source": "agent",
            "tag": "critique",
        })
        self.assertEqual(pin.status_code, 200)
        pin_data = pin.json()
        self.assertEqual(pin_data["note"]["page"], 6)
        self.assertIn("Chapter 6", pin_data["resolved_chapter"])
        self.assertIn(f"doc={doc_id}", pin_data["deep_link"])
        self.assertIn("page=6", pin_data["deep_link"])
        note_id = pin_data["note"]["id"]

        # Space detail aggregates docs + notes
        detail = self.client.get(f"/api/spaces/{space_id}")
        self.assertEqual(detail.status_code, 200)
        sp = detail.json()["space"]
        self.assertEqual(sp["doc_count"], 1)
        self.assertEqual(sp["note_count"], 1)
        self.assertEqual(sp["notes"][0]["id"], note_id)

        # Two-way sync merges local note + existing server agent note
        sync = self.client.post("/api/notes/sync", json={
            "doc_id": doc_id,
            "space_id": space_id,
            "notes": [
                {"id": "sn_local_1", "doc_id": doc_id, "page": 2, "text": "Local margin highlight", "source": "user"},
            ],
        })
        self.assertEqual(sync.status_code, 200)
        synced_ids = {n["id"] for n in sync.json()["notes"]}
        self.assertIn(note_id, synced_ids)
        self.assertIn("sn_local_1", synced_ids)

        # Strict isolation: another visitor CANNOT read or delete this Space or its notes
        other_get = self.other_client.get(f"/api/spaces/{space_id}")
        self.assertEqual(other_get.status_code, 404)
        other_notes = self.other_client.get(f"/api/notes?doc_id={doc_id}")
        self.assertEqual(other_notes.json()["notes"], [])

        # Delete note & Space cleanly
        self.assertEqual(self.client.delete(f"/api/notes/{note_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/spaces/{space_id}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/spaces/{space_id}").status_code, 404)

    def test_agent_token_auth_search_read_pages_and_hermes_skill_zip(self):
        # Upload thesis PDF -> stores chapters + page text
        pdf_toc = _make_thesis_pdf_with_toc()
        ext = self.client.post("/extract", files={"file": ("thesis.pdf", pdf_toc, "application/pdf")})
        self.assertEqual(ext.status_code, 200)
        doc_id = ext.json()["doc_id"]

        # Create workspace & attach thesis
        space_id = self.client.post("/api/spaces", json={"name": "PhD Self-Improvement"}).json()["space"]["id"]
        self.client.post(f"/api/spaces/{space_id}/docs", json={
            "doc_id": doc_id, "server_doc_id": doc_id, "filename": "thesis.pdf", "total_pages": 7,
        })

        # Generate a Personal Agent API Token (mnfz_pat_...)
        t_res = self.client.post("/api/agent/tokens", json={"label": "WhatsApp / Hermes"})
        self.assertEqual(t_res.status_code, 200)
        tok = t_res.json()["token"]
        self.assertTrue(tok["token"].startswith("mnfz_pat_"))
        pat_headers = {"Authorization": f"Bearer {tok['token']}"}

        # Using a completely fresh HTTP client (no browser cookies!) authenticate via mnfz_pat_...
        hermes_client = TestClient(mnfz_app.app)
        sp_list = hermes_client.get("/api/spaces", headers=pat_headers)
        self.assertEqual(sp_list.status_code, 200)
        self.assertTrue(any(s["id"] == space_id for s in sp_list.json()["spaces"]))

        # Search inside workspace for "ORAFT" -> hits page 6 with deep_link!
        srch = hermes_client.get(f"/api/spaces/{space_id}/search?q=ORAFT", headers=pat_headers)
        self.assertEqual(srch.status_code, 200)
        hits = srch.json()["hits"]
        self.assertTrue(any(h["page"] == 6 and "ORAFT" in h["snippet"] for h in hits))

        # Read pages 5..7 via API
        pgs = hermes_client.get(f"/api/docs/{doc_id}/pages?start=5&end=7", headers=pat_headers)
        self.assertEqual(pgs.status_code, 200)
        self.assertEqual([p["page"] for p in pgs.json()["pages"]], [5, 6, 7])

        # Pin a WhatsApp voice note via Hermes token to "Chapter 6" -> resolves to page 6!
        pin = hermes_client.post("/api/notes", headers=pat_headers, json={
            "doc_id": doc_id, "space_id": space_id, "chapter_hint": "Chapter 6",
            "text": "Voice note from WhatsApp about ORAFT.", "source": "voice_note",
        })
        self.assertEqual(pin.status_code, 200)
        self.assertEqual(pin.json()["note"]["page"], 6)
        self.assertEqual(pin.json()["note"]["source"], "voice_note")

        # Revoke token -> subsequent calls with that token MUST return 401
        self.assertEqual(self.client.delete(f"/api/agent/tokens/{tok['id']}").status_code, 200)
        self.assertEqual(hermes_client.get("/api/spaces", headers=pat_headers).status_code, 401)

        # Hermes skill ZIP endpoint returns valid ZIP containing SKILL.md and mnfz_tool.py
        import io, zipfile
        zres = self.client.get("/api/agent/hermes-skill.zip")
        self.assertEqual(zres.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(zres.content), "r") as zf:
            names = set(zf.namelist())
            self.assertIn("mnfz-reader/SKILL.md", names)
            self.assertIn("mnfz-reader/mnfz_tool.py", names)

    def test_server_managed_whatsapp_linking_and_webhook_note_pinning(self):
        # 1. Upload thesis PDF so the user has an active book + chapters
        pdf_toc = _make_thesis_pdf_with_toc()
        ext = self.client.post("/extract", files={"file": ("thesis.pdf", pdf_toc, "application/pdf")})
        self.assertEqual(ext.status_code, 200)
        doc_id = ext.json()["doc_id"]

        # 2. Fetch WhatsApp status -> generates a LINK-XXXXXX code automatically
        st = self.client.get("/api/whatsapp/status")
        self.assertEqual(st.status_code, 200)
        code = st.json()["link_code"]
        self.assertRegex(code, r"^LINK-[A-Z0-9]{6}$")

        # 3. Incoming WhatsApp webhook (Meta Cloud API JSON) with LINK code links phone -> owner
        wh_link = self.other_client.post("/api/whatsapp/webhook", json={
            "entry": [{"changes": [{"value": {"messages": [{"from": "447700900123", "text": {"body": code}}]}}]}]
        })
        self.assertEqual(wh_link.status_code, 200)
        self.assertIn("Connected to Mnfz", wh_link.json()["replies"][0])

        # Verify status now reports connected with normalized phone
        st2 = self.client.get("/api/whatsapp/status").json()
        self.assertEqual(st2["status"], "connected")
        self.assertEqual(st2["phone"], "+447700900123")

        # 4. Incoming WhatsApp message (Twilio form webhook) pinning note to Chapter 6!
        wh_note = self.other_client.post(
            "/api/whatsapp/webhook",
            data={"From": "whatsapp:+447700900123", "Body": "Add a note to Chapter 6: ORAFT evaluation check"},
        )
        self.assertEqual(wh_note.status_code, 200)
        self.assertIn("Page 6", wh_note.text)
        self.assertIn("page=6", wh_note.text)

        # Confirm the WhatsApp note actually landed on page 6 of the user's PDF!
        notes = self.client.get(f"/api/notes?doc_id={doc_id}").json()["notes"]
        self.assertTrue(any(n["page"] == 6 and n["source"] == "whatsapp" and "ORAFT" in n["text"] for n in notes))

        # 5. Built-in /api/whatsapp/test + disconnect
        tst = self.client.post("/api/whatsapp/test", json={"message": "Add a note to Chapter 3: Check methods", "doc_id": doc_id})
        self.assertEqual(tst.status_code, 200)
        self.assertEqual(tst.json()["note"]["page"], 3)

        self.assertEqual(self.client.delete("/api/whatsapp/disconnect").status_code, 200)
        self.assertEqual(self.client.get("/api/whatsapp/status").json()["status"], "pending")

    def test_universal_one_link_mcp_agent_gateway(self):
        # 1. Upload thesis PDF so the user has chapters + searchable pages
        pdf_toc = _make_thesis_pdf_with_toc()
        ext = self.client.post("/extract", files={"file": ("thesis.pdf", pdf_toc, "application/pdf")})
        self.assertEqual(ext.status_code, 200)
        doc_id = ext.json()["doc_id"]

        # 2. Generate 1-click personal Gateway Link
        gw = self.client.post("/api/agent/gateway-link")
        self.assertEqual(gw.status_code, 200)
        self.assertIn("no-store", gw.headers.get("cache-control", ""))
        gw_url = gw.json()["url"]
        token_path = "/mcp/" + gw_url.split("/mcp/")[1]

        # 3. External agent (fresh client, zero cookies) visits GET /mcp/{token} -> readable Markdown manifest
        ext_agent = TestClient(mnfz_app.app)
        get_md = ext_agent.get(token_path)
        self.assertEqual(get_md.status_code, 200)
        self.assertIn("Mnfz Agent Knowledge Gateway", get_md.text)
        self.assertIn("mnfz_pin_note", get_md.text)

        # 4. External MCP client calls initialize -> tools/list -> search -> pin_note -> resources/read
        init_res = ext_agent.post(token_path, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        self.assertEqual(init_res.status_code, 200)
        self.assertEqual(init_res.json()["result"]["serverInfo"]["name"], "mnfz-agent-gateway")

        list_res = ext_agent.post(token_path, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = {t["name"] for t in list_res.json()["result"]["tools"]}
        self.assertIn("mnfz_pin_note", tool_names)
        self.assertIn("mnfz_search_knowledge", tool_names)
        self.assertIn("mnfz_read_pdf_pages", tool_names)

        srch_res = ext_agent.post(token_path, json={
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "mnfz_search_knowledge", "arguments": {"query": "ORAFT"}},
        })
        srch_data = srch_res.json()["result"]["structuredContent"]
        self.assertTrue(any(h["page"] == 6 and "ORAFT" in h["snippet"] for h in srch_data["hits"]))

        pin_res = ext_agent.post(token_path, json={
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {
                "name": "mnfz_pin_note",
                "arguments": {
                    "doc_id": doc_id,
                    "chapter_hint": "Chapter 6",
                    "text": "Cross-check ORAFT governance assumptions.",
                    "agent_name": "Claude",
                },
            },
        })
        pin_data = pin_res.json()["result"]["structuredContent"]
        self.assertTrue(pin_data["ok"])
        self.assertEqual(pin_data["note"]["page"], 6)
        self.assertIn("[Claude]", pin_data["note"]["text"])
        self.assertIn("page=6", pin_data["url"])

        res_read = ext_agent.post(token_path, json={
            "jsonrpc": "2.0", "id": 5, "method": "resources/read",
            "params": {"uri": "mnfz://knowledge/summary"},
        })
        self.assertEqual(res_read.status_code, 200)
        self.assertIn("ORAFT", res_read.json()["result"]["contents"][0]["text"])

        # 5. Regenerating the Gateway link revokes the old one immediately (401)
        gw2 = self.client.post("/api/agent/gateway-link?regenerate=true")
        self.assertEqual(gw2.status_code, 200)
        self.assertEqual(ext_agent.post(token_path, json={"jsonrpc": "2.0", "id": 6, "method": "ping"}).status_code, 401)
        new_path = "/mcp/" + gw2.json()["url"].split("/mcp/")[1]
        self.assertEqual(ext_agent.post(new_path, json={"jsonrpc": "2.0", "id": 7, "method": "ping"}).status_code, 200)

    def test_index_html_has_phase1_spaces_and_deep_link_hooks(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        # Default landing page must be Agent with Recent Readings column + Upload PDF, and ZERO Hermes jargon in UI
        self.assertIn("let libraryFilter = 'agent';", html)
        self.assertNotIn("Hermes", html)
        for marker in (
            'id="railDestSpaces"',
            'id="spacesHomeSection"',
            'id="agentStandaloneView"',
            'id="agentRecentCol"',
            'id="agentUploadPdfBtn"',
            'id="agentConnectOthersBtn"',
            'id="agentGatewayModalOverlay"',
            'id="agentConnectWhatsappBtn"',
            'id="whatsappModalOverlay"',
            'function renderSpacesView(',
            'function submitSpaceChapterNote(',
            'function syncStickyNotesToServer(',
            'function copyStickyNoteDeepLink(',
            'function handleStartupDeepLink(',
            'function openAgentGatewayModal(',
            'function openWhatsappConnectModal(',
            'function sendAgentWorkspaceMessage(',
        ):
            self.assertIn(marker, html, f"Missing Phase 1/Agent marker in index.html: {marker}")


if __name__ == "__main__":
    unittest.main()
