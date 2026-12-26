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
from tests import support  # noqa: E402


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
        user = support.sign_in(self.client)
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

        # Unscoped personal tokens are retired, and an old one asks for reconnection.
        self.assertEqual(self.client.post("/api/agent/tokens", json={"label": "x"}).status_code, 410)
        legacy = support.external().get("/api/spaces", headers={"Authorization": "Bearer mnfz_pat_old"})
        self.assertEqual((legacy.status_code, legacy.json()["error"]["code"]), (401, "RECONNECT_REQUIRED"))

        grant_id, headers = support.grant(user, spaces=[space_id], audience="/api/agent", label="WhatsApp helper")
        helper = support.external()
        listed = helper.get("/api/spaces", headers=headers)
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual([w["id"] for w in listed.json()["workspaces"]], [space_id])
        hits = helper.get(f"/api/spaces/{space_id}/search?q=ORAFT", headers=headers).json()["hits"]
        self.assertTrue(any(h["page"] == 6 and "ORAFT" in h["snippet"] for h in hits))
        pages = helper.post("/api/agent/tools/mnfz_read_pdf_pages", headers=headers,
                            json={"doc_id": doc_id, "start_page": 5, "end_page": 7}).json()["pages"]
        self.assertEqual([p["page"] for p in pages], [5, 6, 7])

        # A chapter name alone is never a place for a mark; the exact words are.
        vague = helper.post("/api/notes", headers=headers, json={"doc_id": doc_id, "chapter_hint": "Chapter 6",
                                                                  "text": "Voice note about ORAFT."})
        self.assertEqual(vague.status_code, 403)
        pinned = helper.post("/api/agent/tools/mnfz_pin_note", headers=headers, json=support.note(
            doc_id, 6, "GeoReason and ORAFT", "Voice note about how ORAFT is grounded.") | {
            "passage": support.passage(doc_id, 6, "GeoReason and ORAFT", after="Body paragraph")})
        self.assertEqual(pinned.status_code, 200, pinned.text)
        self.assertEqual(pinned.json()["anchor"]["page"], 6)
        self.assertEqual(pinned.json()["review"], "proposed")

        self.assertEqual(self.client.delete(f"/api/agent/tokens/{grant_id}").status_code, 200)
        self.assertEqual(helper.get("/api/spaces", headers=headers).status_code, 401)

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
        """The secret one-link gateway is retired; the public address plus consent replaces it."""
        user = support.sign_in(self.client)
        doc_id = support.upload(self.client, _make_thesis_pdf_with_toc(), "thesis.pdf")
        self.assertEqual(self.client.post("/api/agent/gateway-link").status_code, 410)
        self.assertEqual(self.client.post("/api/agent/gateway-link?regenerate=true").status_code, 410)
        outside = support.external()
        for method in (outside.get, outside.post):
            old = method("/mcp/mnfz_pat_supersecretvalue")
            self.assertEqual(old.status_code, 410)
            self.assertNotIn("supersecret", old.text)
            self.assertNotIn("location", old.headers)

        grant_id, headers = support.grant(user, docs=[doc_id], label="Reading helper")
        init = support.rpc(outside, headers, "initialize", {"protocolVersion": "2025-06-18"})
        self.assertEqual(init.json()["result"]["serverInfo"]["name"], "mnfz")
        names = {t["name"] for t in support.rpc(outside, headers, "tools/list").json()["result"]["tools"]}
        self.assertTrue({"mnfz_pin_note", "mnfz_search_knowledge", "mnfz_read_pdf_pages"} <= names)
        hits = support.tool(outside, headers, "mnfz_search_knowledge", {"query": "ORAFT"})["hits"]
        self.assertTrue(any(h["page"] == 6 and "ORAFT" in h["snippet"] for h in hits))
        pinned = support.tool(outside, headers, "mnfz_pin_note", support.note(
            doc_id, 6, "GeoReason and ORAFT", "Cross-check the governance assumptions."))
        self.assertEqual(pinned["error"]["code"], "AMBIGUOUS_QUOTE")      # never guesses
        chosen = pinned["error"]["candidates"][0]
        pinned = support.tool(outside, headers, "mnfz_pin_note", support.note(
            doc_id, 6, "GeoReason and ORAFT", "Cross-check the governance assumptions.") | {
            "passage": support.passage(doc_id, 6, "GeoReason and ORAFT", startIdx=chosen["startIdx"],
                                       endIdx=chosen["endIdx"], page_fp=chosen["page_fp"])})
        self.assertTrue(pinned["ok"])
        self.assertIn("page=6", pinned["deep_link"])
        saved = self.client.get(f"/api/notes?doc_id={doc_id}").json()["notes"]
        mark = next(n for n in saved if n["id"] == pinned["id"])
        self.assertEqual((mark["origin"], mark["author"], mark["review"]), ("assistant", "Reading helper", "proposed"))
        summary = support.rpc(outside, headers, "resources/read", {"uri": "mnfz://knowledge/summary"})
        self.assertIn(doc_id, summary.json()["result"]["contents"][0]["text"])
        self.assertEqual(self.client.delete(f"/user/connections/{grant_id}").status_code, 200)
        self.assertEqual(support.rpc(outside, headers, "ping").status_code, 401)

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
