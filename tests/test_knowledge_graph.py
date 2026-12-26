"""Tests for Ontology-Governed Knowledge Graph v1 (SQLite + MCP Tools + REST API + UI hooks)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.parse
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


def _make_sample_thesis_pdf() -> bytes:
    doc = fitz.open()
    for pno, heading, body in [
        (1, "Chapter 1: Bridging Ontology", "A reusable bridging ontology aligns entities across agents."),
        (2, "Chapter 2: ORAFT Loop", "ORAFT grounds answers in the shared knowledge graph."),
        (3, "Chapter 3: Evaluation", "Token usage drops significantly when agents query compact subgraphs."),
    ]:
        page = doc.new_page(width=595, height=842)
        page.insert_text((60, 80), heading, fontsize=16)
        page.insert_text((60, 140), body, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


class TestKnowledgeGraphAndOntology(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = auth.DB_PATH
        auth.DB_PATH = os.path.join(self._tmp.name, "test_kg.db")
        auth.init_db()
        self.client = TestClient(mnfz_app.app)
        self.other_client = TestClient(mnfz_app.app)

    def tearDown(self):
        auth.DB_PATH = self._old_db
        self._tmp.cleanup()

    def test_ontology_defaults_custom_rules_and_strict_validation(self):
        # 1. Default core ontology
        res = self.client.get("/api/kg/ontology")
        self.assertEqual(res.status_code, 200)
        ont = res.json()["ontology"]
        for et in ("Document", "Concept", "Claim", "Evidence", "Method", "Question", "Note"):
            self.assertIn(et, ont["entity_types"])
        for rt in ("DEFINES", "SUPPORTS", "CONTRADICTS", "EXTENDS", "USES_METHOD", "ANSWERS", "CRITIQUES", "MENTIONED_IN"):
            self.assertIn(rt, ont["relation_types"])

        # 2. Strict ontology validation rejects unknown entity_type and relation_type
        bad_e = self.client.post("/api/kg/entities", json={"name": "MNIST", "entity_type": "Dataset"})
        self.assertEqual(bad_e.status_code, 400)
        self.assertIn("Unknown entity_type", bad_e.json()["error"])

        bad_r = self.client.post(
            "/api/kg/edges",
            json={"from_entity": "ORAFT", "relation_type": "EVALUATES", "to_entity": "MNIST"},
        )
        self.assertEqual(bad_r.status_code, 400)
        self.assertIn("Unknown relation_type", bad_r.json()["error"])

        # 3. User extends ontology with custom Dataset + EVALUATES + governance note
        save = self.client.put(
            "/api/kg/ontology",
            json={
                "custom_entity_types": ["Dataset"],
                "custom_relation_types": ["EVALUATES"],
                "governance_note": "Require page numbers for every Dataset and Claim.",
            },
        )
        self.assertEqual(save.status_code, 200)
        ont2 = save.json()["ontology"]
        self.assertIn("Dataset", ont2["entity_types"])
        self.assertIn("EVALUATES", ont2["relation_types"])
        self.assertIn("Require page numbers", ont2["governance_note"])

        # 4. Now Dataset + EVALUATES succeed!
        ok_e = self.client.post("/api/kg/entities", json={"name": "CampusEnergy-2025", "entity_type": "Dataset", "page": 3})
        self.assertEqual(ok_e.status_code, 200)
        self.assertEqual(ok_e.json()["entity"]["type"], "Dataset")

        ok_r = self.client.post(
            "/api/kg/edges",
            json={
                "from_entity": "ORAFT",
                "from_type": "Method",
                "relation_type": "EVALUATES",
                "to_entity": "CampusEnergy-2025",
                "to_type": "Dataset",
                "evidence_text": "Benchmarked in Chapter 3",
                "page": 3,
            },
        )
        self.assertEqual(ok_r.status_code, 200)
        self.assertEqual(ok_r.json()["edge"]["relation"], "EVALUATES")

    def test_cross_agent_mcp_collaboration_alias_dedup_and_token_saving_subgraph(self):
        user = support.sign_in(self.client)
        doc_id = support.upload(self.client, _make_sample_thesis_pdf(), "thesis.pdf")
        _, a = support.grant(user, docs=[doc_id], label="Agent A")
        _, b = support.grant(user, docs=[doc_id], label="Agent B")
        agent_a, agent_b = support.external(), support.external()

        names = {t["name"] for t in support.rpc(agent_a, a, "tools/list").json()["result"]["tools"]}
        for expected in ("mnfz_get_ontology", "mnfz_kg_upsert_entity", "mnfz_kg_add_relation",
                         "mnfz_kg_query", "mnfz_get_evidence"):
            self.assertIn(expected, names)
        rules = support.tool(agent_a, a, "mnfz_get_ontology")
        self.assertIn("Concept", rules["entity_types"])
        self.assertTrue(support.tool(agent_a, a, "mnfz_get_ontology", {"if_version": rules["version"]})["unchanged"])

        def idea(headers, client, name, kind, summary, page, quote, **extra):
            return support.tool(client, headers, "mnfz_kg_upsert_entity", {
                "request_id": support.request_id(), "rules_version": rules["version"], "name": name,
                "entity_type": kind, "summary": summary,
                "evidence": support.passage(doc_id, page, quote), **extra})

        first = idea(a, agent_a, "ORAFT", "Method", "Ontology Reinforcement and Augmented Fine-Tuning.", 2,
                     "ORAFT grounds answers", aliases=["ORAFT loop"])
        self.assertFalse(first["merged_existing"])
        self.assertEqual(first["review"], "proposed")
        self.assertIn(f"doc={doc_id}", first["deep_link"])
        self.assertIn("page=2", first["deep_link"])
        oraft = first["entity_id"]
        self.assertEqual(self.client.patch(f"/api/kg/entities/{oraft}", json={"status": "verified"}).status_code, 200)

        # A second assistant reuses the idea by alias; verified wording must survive untouched.
        second = idea(b, agent_b, "ORAFT loop", "Method", "Routes answers through ontology rules.", 2,
                      "shared knowledge graph")
        self.assertTrue(second.get("ok"), second)
        self.assertTrue(second["merged_existing"])
        self.assertEqual(second["entity_id"], oraft)
        self.assertNotEqual(second["proposal_id"], first["proposal_id"])
        graph = self.client.get("/api/kg/graph").json()["graph"]
        kept = next(e for e in graph["entities"] if e["id"] == oraft)
        self.assertEqual(kept["summary"], "Ontology Reinforcement and Augmented Fine-Tuning.")
        self.assertEqual(kept["status"], "verified")
        sources = support.tool(agent_a, a, "mnfz_get_evidence", {"target_kind": "idea", "target_id": oraft})
        self.assertEqual({i["author"] for i in sources["items"]}, {"Agent A", "Agent B"})

        bad = support.rpc(agent_b, b, "tools/call", {"name": "mnfz_kg_upsert_entity", "arguments": {
            "request_id": support.request_id(), "rules_version": rules["version"], "name": "Foo",
            "entity_type": "NotInOntology", "summary": "x", "evidence": support.passage(doc_id, 2, "ORAFT")}})
        self.assertTrue(bad.json()["result"]["isError"])
        self.assertEqual(bad.json()["result"]["structuredContent"]["error"]["code"], "TYPE_NOT_ALLOWED")

        claim = idea(b, agent_b, "Subgraph queries cut token overhead", "Claim", "Compact queries cost less.", 3,
                     "Token usage drops significantly")["entity_id"]
        relation = {"rules_version": rules["version"], "from_id": claim, "relation_type": "SUPPORTS", "to_id": oraft,
                    "evidence_text": "Chapter 3 reports lower token cost.",
                    "evidence": support.passage(doc_id, 3, "compact subgraphs")}
        # No implicit ideas: unknown names are refused.
        refused = support.tool(agent_b, b, "mnfz_kg_add_relation",
                               {**relation, "request_id": support.request_id(), "to_id": "ORAFT loop"})
        self.assertEqual(refused["error"]["code"], "INVALID_INPUT")
        link = support.tool(agent_b, b, "mnfz_kg_add_relation", {**relation, "request_id": support.request_id()})
        self.assertTrue(link["ok"])
        self.assertIn("page=3", link["deep_link"])
        idea(a, agent_a, "Unrelated Cooking Recipe", "Note", "Nothing to do with this.", 1, "A reusable")

        sub = support.tool(agent_a, a, "mnfz_kg_query", {"query": "ORAFT", "hops": 1})
        found = {e["name"] for e in sub["ideas"]}
        self.assertIn("ORAFT", found)
        self.assertIn("Subgraph queries cut token overhead", found)
        self.assertNotIn("Unrelated Cooking Recipe", found)
        self.assertEqual([c["type"] for c in sub["connections"]], ["SUPPORTS"])
        self.assertLessEqual(len(json.dumps(sub, ensure_ascii=False).encode()), 4096)
        self.assertTrue(support.tool(agent_a, a, "mnfz_kg_query", {"since_seq": sub["change_seq"]})["unchanged"])

        for uri, expected in (("mnfz://knowledge/ontology", "SUPPORTS"), ("mnfz://knowledge/graph", "ORAFT")):
            res = support.rpc(agent_a, a, "resources/read", {"uri": uri})
            self.assertIn(expected, res.json()["result"]["contents"][0]["text"])

        self.assertEqual(self.other_client.patch(f"/api/kg/entities/{oraft}", json={"status": "verified"}).status_code, 404)
        self.assertEqual(self.other_client.get("/api/kg/graph").json()["graph"]["total_entities"], 0)
        self.assertEqual(self.client.delete(f"/api/kg/entities/{oraft}").status_code, 200)
        after = self.client.get("/api/kg/graph").json()["graph"]
        self.assertFalse(any(e["id"] == oraft for e in after["entities"]))
        self.assertEqual(len(after["edges"]), 0)

    def test_mcp_oauth21_discovery_pkce_consent_and_bearer_access(self):
        unauth = self.other_client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(unauth.status_code, 401)
        self.assertIn("resource_metadata=", unauth.headers.get("www-authenticate", ""))
        self.assertIn("/.well-known/oauth-protected-resource", unauth.headers.get("www-authenticate", ""))
        public = self.other_client.get("/mcp")
        self.assertEqual(public.status_code, 200)
        self.assertIn("OAuth 2.1", public.text)
        self.assertNotIn("mnfz_pat_", public.text)
        resource = self.other_client.get("/.well-known/oauth-protected-resource").json()["resource"]
        self.assertTrue(resource.endswith("/mcp"))
        server = self.other_client.get("/.well-known/oauth-authorization-server").json()
        self.assertEqual(server["code_challenge_methods_supported"], ["S256"])
        self.assertTrue(server["registration_endpoint"].endswith("/oauth/register"))
        bad = self.other_client.post("/oauth/register",
                                     json={"client_name": "Evil", "redirect_uris": ["javascript:alert(1)"]})
        self.assertEqual(bad.status_code, 400)
        callback = "http://localhost:5173/callback"
        client_id = self.other_client.post("/oauth/register", json={
            "client_name": "Desk Assistant", "redirect_uris": [callback]}).json()["client_id"]
        verifier = "mnfz-pkce-verifier-0123456789abcdefghijklmnopqrstuvwxyz"
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params = {"response_type": "code", "client_id": client_id, "redirect_uri": callback,
                  "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz123",
                  "resource": resource}

        # A guest browser is never offered an Allow button.
        guest = TestClient(mnfz_app.app).get("/oauth/authorize", params=params)
        self.assertEqual(guest.status_code, 200)
        self.assertNotIn('value="allow"', guest.text)

        user = support.sign_in(self.client)
        doc_id = support.upload(self.client, _make_sample_thesis_pdf(), "thesis.pdf")
        page = self.client.get("/oauth/authorize", params=params)
        self.assertEqual(page.status_code, 200)
        self.assertIn("Desk Assistant", page.text)
        self.assertIn(user["email"], page.text)
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertEqual(page.headers["x-frame-options"], "DENY")
        handle = re.search(r'name="request" value="([^"]+)"', page.text).group(1)
        csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
        form = {"request": handle, "csrf": csrf, "decision": "allow", "doc": [doc_id],
                "scope": ["books:read", "mnjm:suggest"]}
        approve = self.client.post("/approve", data=form, follow_redirects=False)
        self.assertEqual(approve.status_code, 302)
        query = urllib.parse.parse_qs(urllib.parse.urlparse(approve.headers["location"]).query)
        self.assertEqual(query["state"][0], "xyz123")
        self.assertEqual(self.client.post("/approve", data=form, follow_redirects=False).status_code, 404)

        exchange = {"grant_type": "authorization_code", "code": query["code"][0], "client_id": client_id,
                    "redirect_uri": callback, "code_verifier": verifier, "resource": resource}
        issued = self.other_client.post("/oauth/token", data=exchange)
        self.assertEqual(issued.status_code, 200, issued.text)
        self.assertEqual(issued.json()["token_type"], "Bearer")
        self.assertEqual(self.other_client.post("/oauth/token", data=exchange).status_code, 400)
        headers = {"Authorization": f"Bearer {issued.json()['access_token']}"}
        rules = support.tool(self.other_client, headers, "mnfz_get_ontology")
        saved = support.tool(self.other_client, headers, "mnfz_kg_upsert_entity", {
            "request_id": support.request_id(), "rules_version": rules["version"], "name": "Zero-Secret OAuth",
            "entity_type": "Method", "summary": "Approval without pasted secrets.",
            "evidence": support.passage(doc_id, 1, "reusable bridging ontology")})
        self.assertTrue(saved.get("ok"), saved)
        graph = self.client.get("/api/kg/graph").json()["graph"]
        self.assertTrue(any(e["name"] == "Zero-Secret OAuth" for e in graph["entities"]))
        tokens = self.client.get("/api/agent/tokens").json()["tokens"]
        self.assertEqual([t["label"] for t in tokens], ["Desk Assistant"])

    def test_universal_connect_prompt_and_device_pairing_flow(self):
        reference = self.other_client.get("/connect")
        self.assertEqual(reference.status_code, 200)
        for expected in ("/api/agent/pair/start", "/api/agent/pair/poll", "Mnjm"):
            self.assertIn(expected, reference.text)
        for absent in ("mnfz_pat_", "Hello AI Agent", "Claude", "ChatGPT", "Cursor", "Codex", "Antigravity"):
            self.assertNotIn(absent, reference.text)

        start = self.other_client.post("/api/agent/pair/start", json={
            "agent_name": "Instinct Agent", "scopes": ["books:read", "mnjm:suggest"]}).json()
        self.assertTrue(start["user_code"].startswith("MNFZ-"))
        self.assertEqual(start["interval"], 5)
        self.assertIn(f"/pair/{start['user_code']}", start["verification_url"])
        poll = {"device_code": start["device_code"]}
        pending = self.other_client.post("/api/agent/pair/poll", json=poll)
        self.assertEqual(pending.status_code, 202)
        self.assertEqual(pending.json()["status"], "authorization_pending")
        hurried = self.other_client.post("/api/agent/pair/poll", json=poll)
        self.assertEqual((hurried.status_code, hurried.json()["interval"]), (429, 10))

        support.sign_in(self.client)
        doc_id = support.upload(self.client, _make_sample_thesis_pdf(), "thesis.pdf")
        page = self.client.get(f"/pair/{start['user_code']}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Instinct Agent", page.text)
        self.assertIn(start["user_code"], page.text)
        handle = re.search(r'name="request" value="([^"]+)"', page.text).group(1)
        csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
        done = self.client.post("/approve", data={"request": handle, "csrf": csrf, "decision": "allow",
                                                  "scope": ["books:read", "mnjm:suggest"], "doc": [doc_id]})
        self.assertEqual(done.status_code, 200)
        self.assertIn("Approved", done.text)

        claimed = self.other_client.post("/api/agent/pair/poll", json=poll)
        self.assertEqual(claimed.status_code, 200)
        token = claimed.json()["access_token"]
        self.assertTrue(token.startswith("mnfz_at_"))
        self.assertEqual(self.other_client.post("/api/agent/pair/poll", json=poll).status_code, 400)
        headers = {"Authorization": f"Bearer {token}"}
        # Generic REST writes and the other audience both refuse this credential.
        refused = self.other_client.post("/api/kg/entities", headers=headers,
                                         json={"name": "Sneaky", "entity_type": "Method"})
        self.assertEqual((refused.status_code, refused.json()["error"]["code"]), (403, "SCOPE_REQUIRED"))
        self.assertEqual(support.rpc(self.other_client, headers, "ping").status_code, 401)
        rules = self.other_client.post("/api/agent/tools/mnfz_get_ontology", headers=headers, json={}).json()
        added = self.other_client.post("/api/agent/tools/mnfz_kg_upsert_entity", headers=headers, json={
            "request_id": support.request_id(), "rules_version": rules["version"], "name": "Device Pairing",
            "entity_type": "Method", "summary": "A code compared by the reader.",
            "evidence": support.passage(doc_id, 1, "reusable bridging ontology")})
        self.assertEqual(added.status_code, 200, added.text)
        graph = self.client.get("/api/kg/graph").json()["graph"]
        self.assertTrue(any(e["name"] == "Device Pairing" for e in graph["entities"]))
        tokens = self.client.get("/api/agent/tokens").json()["tokens"]
        self.assertTrue(any(t["label"] == "Instinct Agent" for t in tokens))

    def test_signed_in_pdf_and_notes_persist_across_logout_and_fresh_browser_login(self):
        old_data_dir = os.environ.get("MNFZ_DATA_DIR")
        os.environ["MNFZ_DATA_DIR"] = self._tmp.name
        try:
            # Create two separate Google accounts
            u1 = auth.get_or_create_user({"sub": "google_sub_1", "email": "reader1@example.com", "name": "Reader One"})
            u2 = auth.get_or_create_user({"sub": "google_sub_2", "email": "reader2@example.com", "name": "Reader Two"})
            jwt1 = auth.create_app_token(u1)
            jwt2 = auth.create_app_token(u2)
            h1 = {"Authorization": f"Bearer {jwt1}"}
            h2 = {"Authorization": f"Bearer {jwt2}"}

            # 1. Agent signs into Account 1 in Browser A, uploads thesis.pdf + adds a note on page 2
            browser_a = TestClient(mnfz_app.app)
            pdf_bytes = _make_sample_thesis_pdf()
            ext = browser_a.post(
                "/extract",
                headers=h1,
                files={"file": ("thesis.pdf", pdf_bytes, "application/pdf")},
            )
            self.assertEqual(ext.status_code, 200)
            doc_id = ext.json()["doc_id"]

            sync_res = browser_a.post(
                "/api/notes/sync",
                headers=h1,
                json={
                    "doc_id": doc_id,
                    "notes": [{"id": "n_agent_1", "doc_id": doc_id, "page": 2, "text": "Key ORAFT insight from agent", "source": "agent"}],
                },
            )
            self.assertEqual(sync_res.status_code, 200)

            # 2. Agent logs out; User logs into Account 1 in a completely fresh Browser B (zero cookies!)
            browser_b = TestClient(mnfz_app.app)
            docs_res = browser_b.get("/user/docs", headers=h1)
            self.assertEqual(docs_res.status_code, 200)
            docs = docs_res.json()["docs"]
            self.assertEqual(len(docs), 1)
            self.assertEqual(docs[0]["doc_id"], doc_id)
            self.assertEqual(docs[0]["filename"], "thesis.pdf")
            self.assertTrue(docs[0]["has_file"])
            self.assertEqual(docs[0]["note_count"], 1)

            # 3. Browser B downloads the saved PDF file cleanly & verifies exact bytes
            file_res = browser_b.get(f"/user/docs/{doc_id}/file", headers=h1)
            self.assertEqual(file_res.status_code, 200)
            self.assertEqual(file_res.headers["content-type"], "application/pdf")
            self.assertEqual(file_res.content, pdf_bytes)

            # 4. Browser B sees the agent's note on page 2!
            notes_res = browser_b.get(f"/api/notes?doc_id={doc_id}", headers=h1)
            self.assertEqual(notes_res.status_code, 200)
            self.assertTrue(any(n["page"] == 2 and "ORAFT insight" in n["text"] for n in notes_res.json()["notes"]))

            # 5. Strict privacy isolation: Account 2 cannot download Account 1's PDF
            other_res = browser_b.get(f"/user/docs/{doc_id}/file", headers=h2)
            self.assertEqual(other_res.status_code, 404)

            # 6. Deleting the doc removes both DB row and stored PDF binary
            del_res = browser_b.delete(f"/user/docs/{doc_id}", headers=h1)
            self.assertEqual(del_res.status_code, 200)
            self.assertEqual(browser_b.get(f"/user/docs/{doc_id}/file", headers=h1).status_code, 404)
            self.assertEqual(len(browser_b.get("/user/docs", headers=h1).json()["docs"]), 0)
        finally:
            if old_data_dir is None:
                os.environ.pop("MNFZ_DATA_DIR", None)
            else:
                os.environ["MNFZ_DATA_DIR"] = old_data_dir

    def test_mnjm_brief_export_universal_import_and_standalone_page(self):
        # 1. Upload a PDF so page-anchored notes from pasted chat replies can land on exact pages
        ext = self.client.post("/extract", files={"file": ("thesis.pdf", _make_sample_thesis_pdf(), "application/pdf")})
        self.assertEqual(ext.status_code, 200)
        doc_id = ext.json()["doc_id"]

        # 2. Import natural bullet lines pasted from any chat-only assistant
        pasted_bullets = """
        - [Method] ORAFT [aka: ORAFT loop]: Ontology Reinforcement and Augmented Fine-Tuning (p. 2)
        - [Concept] Bridging Ontology: Aligns concepts across multiple agents (p. 1)
        - Bridging Ontology -> SUPPORTS -> ORAFT (Prevents duplicate nodes)
        - Note (p. 3): Compare token savings across 1-hop vs 2-hop queries
        """
        imp1 = self.client.post(
            "/api/kg/import",
            json={"text": pasted_bullets, "source_agent": "Chat Assistant", "doc_id": doc_id},
        )
        self.assertEqual(imp1.status_code, 200)
        d1 = imp1.json()
        self.assertEqual(d1["entities_added"], 2)
        self.assertEqual(d1["relations_added"], 1)
        self.assertEqual(d1["notes_added"], 1)

        # 3. Import a JSON reply referencing the alias "ORAFT loop" -> must MERGE, not duplicate!
        pasted_json = '''```json
        {
          "entities": [
            {"name": "ORAFT loop", "type": "Method", "summary": "Also enforces governance rules."}
          ]
        }
        ```'''
        imp2 = self.client.post("/api/kg/import", json={"text": pasted_json, "source_agent": "Second Assistant"})
        self.assertEqual(imp2.status_code, 200)
        self.assertEqual(imp2.json()["entities_merged"], 1)
        self.assertEqual(imp2.json()["entities_added"], 0)

        # 4. Export compact Mnjm Brief -> verify token count + both ideas + relation + note are present
        br = self.client.get("/api/kg/brief")
        self.assertEqual(br.status_code, 200)
        bd = br.json()
        self.assertGreater(bd["approx_tokens"], 20)
        self.assertIn("ORAFT", bd["brief_markdown"])
        self.assertIn("Bridging Ontology -> SUPPORTS -> ORAFT", bd["brief_markdown"])
        self.assertNotIn("Compare token savings", bd["brief_markdown"])     # private notes are opt-in
        with_notes = self.client.get("/api/kg/brief?notes=1").json()["brief_markdown"]
        self.assertIn("Compare token savings", with_notes)

        # Preview saves nothing; confirm saves only the ticked rows of exactly that text.
        before = self.client.get("/api/kg/graph").json()["graph"]["total_entities"]
        pasted = "- [Concept] Calm Reading: Fewer controls (p. 1)\n- [Claim] Extra: not wanted\n- Note (p. 1): later"
        preview = self.client.post("/api/kg/import", json={"mode": "preview", "text": pasted, "doc_id": doc_id}).json()
        self.assertEqual([r["type"] for r in preview["rows"]], ["idea", "idea", "note"])
        self.assertEqual(self.client.get("/api/kg/graph").json()["graph"]["total_entities"], before)
        confirm = {"mode": "confirm", "text": pasted, "doc_id": doc_id, "digest": preview["digest"],
                   "selected": [preview["rows"][0]["key"], preview["rows"][2]["key"]]}
        changed = self.client.post("/api/kg/import", json={**confirm, "text": pasted + " edited"})
        self.assertEqual(changed.status_code, 409)
        saved = self.client.post("/api/kg/import", json=confirm).json()
        self.assertEqual((saved["entities_added"], saved["notes_needing_passage"]), (1, 1))
        draft = next(n for n in self.client.get(f"/api/notes?doc_id={doc_id}").json()["notes"] if n["text"] == "later")
        self.assertEqual((draft["anchor_state"], draft["startIdx"]), ("needs_selection", None))

        # 5. Standalone browser-agent-friendly /mnjm page serves cleanly with WebMCP hooks
        pg = self.client.get("/mnjm")
        self.assertEqual(pg.status_code, 200)
        self.assertIn("Mnjm Knowledge Space", pg.text)
        self.assertIn("navigator.modelContext", pg.text)
        self.assertIn('id="importForm"', pg.text)

    def test_index_html_has_knowledge_graph_and_ontology_ui_hooks(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Hermes", html)
        self.assertIn(">Mnjm<", html)
        self.assertIn("منجم", html)
        self.assertIn("navigator.modelContext", html)
        for marker in (
            'id="agentOpenKgBtn"',
            'id="kgModalOverlay"',
            'id="kgTabGraph"',
            'id="kgTabShare"',
            'id="kgTabOntology"',
            'function openKgModal(',
            'function closeKgModal(',
            'function buildKgSvgMarkup(',
            'function submitKgAddEntity(',
            'function submitKgAddEdge(',
            'function submitKgOntologySave(',
            'function copyMnjmBrief(',
            'function submitKgImport(',
            'function verifyKgEntity(',
        ):
            self.assertIn(marker, html, f"Missing Knowledge Graph UI marker in index.html: {marker}")


if __name__ == "__main__":
    unittest.main()
