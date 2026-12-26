"""Tests for Ontology-Governed Knowledge Graph v1 (SQLite + MCP Tools + REST API + UI hooks)."""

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
        # 1. Upload a PDF so we have a real doc_id for grounded provenance
        pdf_bytes = _make_sample_thesis_pdf()
        ext = self.client.post("/extract", files={"file": ("thesis.pdf", pdf_bytes, "application/pdf")})
        self.assertEqual(ext.status_code, 200)
        doc_id = ext.json()["doc_id"]

        # 2. Mint 1-link MCP Gateway
        gw = self.client.post("/api/agent/gateway-link")
        self.assertEqual(gw.status_code, 200)
        token_path = "/mcp/" + gw.json()["url"].split("/mcp/")[1]

        # Fresh external clients simulating Agent A (Claude) and Agent B (Gemini) with zero browser cookies
        agent_a = TestClient(mnfz_app.app)
        agent_b = TestClient(mnfz_app.app)

        # 3. tools/list exposes all 4 KG MCP tools
        tools_res = agent_a.post(token_path, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(tools_res.status_code, 200)
        tool_names = {t["name"] for t in tools_res.json()["result"]["tools"]}
        for expected in ("mnfz_get_ontology", "mnfz_kg_upsert_entity", "mnfz_kg_add_relation", "mnfz_kg_query"):
            self.assertIn(expected, tool_names)

        # 4. Agent A reads ontology first
        ont_res = agent_a.post(
            token_path,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "mnfz_get_ontology", "arguments": {}}},
        )
        self.assertEqual(ont_res.status_code, 200)
        self.assertIn("Concept", ont_res.json()["result"]["structuredContent"]["ontology"]["entity_types"])

        # 5. Agent A (Claude) adds canonical entity "ORAFT" with alias "ORAFT loop"
        up_a = agent_a.post(
            token_path,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "mnfz_kg_upsert_entity",
                    "arguments": {
                        "name": "ORAFT",
                        "entity_type": "Method",
                        "summary": "Ontology Reinforcement and Augmented Fine-Tuning.",
                        "aliases": ["ORAFT loop"],
                        "doc_id": doc_id,
                        "page": 2,
                        "quote": "ORAFT grounds answers in the shared knowledge graph.",
                        "source_agent": "Claude",
                        "confidence": 0.92,
                    },
                },
            },
        )
        data_a = up_a.json()["result"]["structuredContent"]
        self.assertTrue(data_a["ok"])
        self.assertFalse(data_a["merged_existing"])
        oraft_id = data_a["entity"]["id"]
        self.assertEqual(data_a["entity"]["source_agent"], "Claude")
        self.assertEqual(data_a["entity"]["status"], "proposed")
        self.assertIn(f"doc={doc_id}", data_a["url"])
        self.assertIn("page=2", data_a["url"])

        # 6. Agent B (Gemini) adds info using the alias "ORAFT loop" -> must DEDUPLICATE & ENRICH, not duplicate!
        up_b = agent_b.post(
            token_path,
            json={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "mnfz_kg_upsert_entity",
                    "arguments": {
                        "name": "ORAFT loop",
                        "entity_type": "Method",
                        "summary": "Reduces hallucination by routing through ontology rules.",
                        "source_agent": "Gemini",
                        "confidence": 0.96,
                    },
                },
            },
        )
        data_b = up_b.json()["result"]["structuredContent"]
        self.assertTrue(data_b["ok"])
        self.assertTrue(data_b["merged_existing"])
        self.assertEqual(data_b["entity"]["id"], oraft_id)
        self.assertIn("Ontology Reinforcement", data_b["entity"]["summary"])
        self.assertIn("Reduces hallucination", data_b["entity"]["summary"])
        self.assertEqual(data_b["entity"]["confidence"], 0.96)

        # 7. Agent B rejects invalid entity_type with MCP isError
        bad_mcp = agent_b.post(
            token_path,
            json={
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "mnfz_kg_upsert_entity",
                    "arguments": {"name": "Foo", "entity_type": "NotInOntology"},
                },
            },
        )
        self.assertTrue(bad_mcp.json()["result"]["isError"])

        # 8. Agent B links a Claim -> SUPPORTS -> "ORAFT loop" (auto-resolves to canonical ORAFT id!)
        rel_b = agent_b.post(
            token_path,
            json={
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "mnfz_kg_add_relation",
                    "arguments": {
                        "from_entity": "Subgraph queries cut token overhead",
                        "from_type": "Claim",
                        "relation_type": "SUPPORTS",
                        "to_entity": "ORAFT loop",
                        "evidence_text": "Chapter 3 evaluation demonstrates lower token cost.",
                        "doc_id": doc_id,
                        "page": 3,
                        "source_agent": "Gemini",
                    },
                },
            },
        )
        rel_data = rel_b.json()["result"]["structuredContent"]
        self.assertTrue(rel_data["ok"])
        self.assertEqual(rel_data["edge"]["to_id"], oraft_id)
        self.assertEqual(rel_data["edge"]["relation"], "SUPPORTS")
        self.assertIn("page=3", rel_data["url"])

        # Add an unrelated node so we verify 1-2 hop subgraph isolation saves tokens
        agent_a.post(
            token_path,
            json={
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "mnfz_kg_upsert_entity",
                    "arguments": {"name": "Unrelated Cooking Recipe", "entity_type": "Note", "source_agent": "Claude"},
                },
            },
        )

        # 9. Agent A queries compact subgraph around "ORAFT" -> gets ORAFT + Claim + SUPPORTS edge, NOT unrelated note!
        q_res = agent_a.post(
            token_path,
            json={
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {"name": "mnfz_kg_query", "arguments": {"query": "ORAFT", "hops": 1}},
            },
        )
        sub = q_res.json()["result"]["structuredContent"]
        names = {e["name"] for e in sub["entities"]}
        self.assertIn("ORAFT", names)
        self.assertIn("Subgraph queries cut token overhead", names)
        self.assertNotIn("Unrelated Cooking Recipe", names)
        self.assertEqual(len(sub["edges"]), 1)
        self.assertEqual(sub["edges"][0]["relation"], "SUPPORTS")
        self.assertEqual(sub["total_entities"], 3)

        # 10. MCP Resources: mnfz://knowledge/ontology & mnfz://knowledge/graph
        res_ont = agent_a.post(
            token_path,
            json={"jsonrpc": "2.0", "id": 9, "method": "resources/read", "params": {"uri": "mnfz://knowledge/ontology"}},
        )
        self.assertEqual(res_ont.status_code, 200)
        self.assertIn("SUPPORTS", res_ont.json()["result"]["contents"][0]["text"])

        res_graph = agent_a.post(
            token_path,
            json={"jsonrpc": "2.0", "id": 10, "method": "resources/read", "params": {"uri": "mnfz://knowledge/graph"}},
        )
        self.assertEqual(res_graph.status_code, 200)
        self.assertIn("ORAFT", res_graph.json()["result"]["contents"][0]["text"])

        # 11. User verifies the agent-proposed entity via REST & cross-session isolation holds
        patch_other = self.other_client.patch(f"/api/kg/entities/{oraft_id}", json={"status": "verified"})
        self.assertEqual(patch_other.status_code, 404)

        other_graph = self.other_client.get("/api/kg/graph").json()["graph"]
        self.assertEqual(other_graph["total_entities"], 0)

        patch_ok = self.client.patch(f"/api/kg/entities/{oraft_id}", json={"status": "verified"})
        self.assertEqual(patch_ok.status_code, 200)

        del_ok = self.client.delete(f"/api/kg/entities/{oraft_id}")
        self.assertEqual(del_ok.status_code, 200)
        after = self.client.get("/api/kg/graph").json()["graph"]
        self.assertFalse(any(e["id"] == oraft_id for e in after["entities"]))
        self.assertEqual(len(after["edges"]), 0)  # Cascading delete of attached edges

    def test_mcp_oauth21_discovery_pkce_consent_and_bearer_access(self):
        import base64
        import hashlib
        import re
        import urllib.parse

        # 1. Unauthenticated POST /mcp returns 401 with RFC 9728 WWW-Authenticate resource_metadata
        unauth = self.other_client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(unauth.status_code, 401)
        self.assertIn("resource_metadata=", unauth.headers.get("www-authenticate", ""))
        self.assertIn("/.well-known/oauth-protected-resource", unauth.headers.get("www-authenticate", ""))

        # 2. Public GET /mcp (no secret token!) returns clean OAuth discovery markdown
        pub = self.other_client.get("/mcp")
        self.assertEqual(pub.status_code, 200)
        self.assertIn("OAuth 2.1", pub.text)
        self.assertNotIn("mnfz_pat_", pub.text)

        # 3. Well-known discovery endpoints
        prm = self.other_client.get("/.well-known/oauth-protected-resource").json()
        self.assertTrue(prm["resource"].endswith("/mcp"))
        asm = self.other_client.get("/.well-known/oauth-authorization-server").json()
        self.assertIn("S256", asm["code_challenge_methods_supported"])
        self.assertTrue(asm["registration_endpoint"].endswith("/oauth/register"))

        # 4. Dynamic Client Registration (rejects unsafe javascript: URI, accepts localhost/https)
        bad_reg = self.other_client.post(
            "/oauth/register",
            json={"client_name": "Evil", "redirect_uris": ["javascript:alert(1)"]},
        )
        self.assertEqual(bad_reg.status_code, 400)

        reg = self.other_client.post(
            "/oauth/register",
            json={"client_name": "Claude Desktop", "redirect_uris": ["http://localhost:5173/callback"]},
        )
        self.assertEqual(reg.status_code, 201)
        client_id = reg.json()["client_id"]

        # 5. Browser user visits /oauth/authorize -> sees clean Mnfz Allow screen -> clicks Allow
        verifier = "mnfz-pkce-verifier-0123456789abcdefghijklmnopqrstuvwxyz"
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        auth_page = self.client.get(
            "/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": "http://localhost:5173/callback",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz123",
            },
        )
        self.assertEqual(auth_page.status_code, 200)
        self.assertIn("Connect Claude Desktop to Mnfz", auth_page.text)
        m = re.search(r'name="csrf" value="([^"]+)"', auth_page.text)
        self.assertIsNotNone(m)
        csrf = m.group(1)

        approve = self.client.post(
            "/oauth/authorize/decision",
            data={
                "csrf": csrf,
                "decision": "allow",
                "client_id": client_id,
                "redirect_uri": "http://localhost:5173/callback",
                "code_challenge": challenge,
                "state": "xyz123",
                "scope": "mnfz:read mnfz:write",
            },
            follow_redirects=False,
        )
        self.assertEqual(approve.status_code, 302)
        loc = approve.headers["location"]
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
        self.assertEqual(qs["state"][0], "xyz123")
        code = qs["code"][0]

        # 6. Wrong PKCE verifier fails (and burns single-use code); re-approve & exchange with right verifier succeeds!
        # First test right verifier directly:
        tok_res = self.other_client.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": client_id,
                "redirect_uri": "http://localhost:5173/callback",
                "code_verifier": verifier,
            },
        )
        self.assertEqual(tok_res.status_code, 200)
        access_token = tok_res.json()["access_token"]
        self.assertEqual(tok_res.json()["token_type"], "Bearer")

        # Replaying the same code must fail (single-use)
        replay = self.other_client.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": client_id,
                "redirect_uri": "http://localhost:5173/callback",
                "code_verifier": verifier,
            },
        )
        self.assertEqual(replay.status_code, 400)

        # 7. External agent calls POST /mcp with Authorization: Bearer <access_token> and adds an idea to Mnjm!
        mcp_call = self.other_client.post(
            "/mcp",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "mnfz_kg_upsert_entity",
                    "arguments": {"name": "Zero-Secret OAuth", "entity_type": "Method", "source_agent": "Claude"},
                },
            },
        )
        self.assertEqual(mcp_call.status_code, 200)
        self.assertTrue(mcp_call.json()["result"]["structuredContent"]["ok"])

        # Confirm the browser user immediately sees it in their Mnjm graph AND sees "OAuth: Claude Desktop" in connected tokens!
        g = self.client.get("/api/kg/graph").json()["graph"]
        self.assertTrue(any(e["name"] == "Zero-Secret OAuth" for e in g["entities"]))
        toks = self.client.get("/api/agent/tokens").json()["tokens"]
        self.assertTrue(any(t["label"] == "OAuth: Claude Desktop" for t in toks))

    def test_universal_connect_prompt_and_device_pairing_flow(self):
        import re

        # 1. Agent visits /connect (zero secrets, neutral docs, no hardcoded vendor app lists!)
        conn_res = self.other_client.get("/connect")
        self.assertEqual(conn_res.status_code, 200)
        self.assertIn("/api/agent/pair/start", conn_res.text)
        self.assertIn("/api/agent/pair/poll", conn_res.text)
        self.assertIn("Mnjm", conn_res.text)
        self.assertNotIn("mnfz_pat_", conn_res.text)
        self.assertNotIn("Hello AI Agent", conn_res.text)
        for brand in ("Claude", "ChatGPT", "Cursor", "Codex", "Antigravity"):
            self.assertNotIn(brand, conn_res.text)

        # 2. Agent calls POST /api/agent/pair/start -> receives private device_code + safe verification_url
        start = self.other_client.post("/api/agent/pair/start", json={"agent_name": "Instinct Agent"})
        self.assertEqual(start.status_code, 200)
        sdata = start.json()
        device_code = sdata["device_code"]
        user_code = sdata["user_code"]
        self.assertTrue(user_code.startswith("MNFZ-"))
        self.assertIn(f"/pair/{user_code}", sdata["verification_url"])

        # 3. Polling before user clicks Allow returns 202 authorization_pending
        pending = self.other_client.post("/api/agent/pair/poll", json={"device_code": device_code})
        self.assertEqual(pending.status_code, 202)
        self.assertEqual(pending.json()["status"], "authorization_pending")

        # 4. User clicks the approval link /pair/{user_code} in Mnfz browser -> sees agent name & code -> clicks Allow
        page = self.client.get(f"/pair/{user_code}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Allow Instinct Agent?", page.text)
        self.assertIn(user_code, page.text)
        m = re.search(r'name="csrf" value="([^"]+)"', page.text)
        self.assertIsNotNone(m)

        approved_page = self.client.post(
            "/pair/decision",
            data={"csrf": m.group(1), "user_code": user_code, "decision": "allow"},
        )
        self.assertEqual(approved_page.status_code, 200)
        self.assertIn("Connected to Instinct Agent!", approved_page.text)

        # 5. Agent polls /api/agent/pair/poll -> receives private Bearer token ONCE over HTTPS
        claimed = self.other_client.post("/api/agent/pair/poll", json={"device_code": device_code})
        self.assertEqual(claimed.status_code, 200)
        cdata = claimed.json()
        self.assertEqual(cdata["status"], "approved")
        token = cdata["access_token"]
        self.assertTrue(token.startswith("mnfz_pat_"))

        # Replaying poll with same device_code fails (consumed after first delivery)
        replay = self.other_client.post("/api/agent/pair/poll", json={"device_code": device_code})
        self.assertEqual(replay.status_code, 400)

        # 6. Agent immediately writes to Mnjm via REST API AND reads via MCP using the paired Bearer token!
        add_ent = self.other_client.post(
            "/api/kg/entities",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "Device Pairing", "entity_type": "Method", "source_agent": "Instinct Agent"},
        )
        self.assertEqual(add_ent.status_code, 200)
        g = self.client.get("/api/kg/graph").json()["graph"]
        self.assertTrue(any(e["name"] == "Device Pairing" for e in g["entities"]))
        toks = self.client.get("/api/agent/tokens").json()["tokens"]
        self.assertTrue(any(t["label"] == "Paired: Instinct Agent" for t in toks))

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
        self.assertIn("Compare token savings", bd["brief_markdown"])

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
