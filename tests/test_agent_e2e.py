"""Two assistants use every tool end to end through MCP and HTTP, then the reader takes over."""
import json
import unittest
import uuid

from fastapi.testclient import TestClient

import app as server
import identity
from tests import support
from tests.make_pdfs import build

ALL_SCOPES = ("books:read", "notes:read", "annotations:suggest", "mnjm:read", "mnjm:suggest", "pdf:add")


def rid():
    return str(uuid.uuid4())


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client, f"e2e-{self._testMethodName}")
        self.doc = support.upload(self.client, build(30))
        self.space = self.client.post("/api/spaces", json={"name": "Study"}).json()["space"]["id"]
        self.client.post(f"/api/spaces/{self.space}/docs", json={"doc_id": self.doc, "filename": "b.pdf"})
        self.used = set()

    def connect(self, label, audience="/mcp", scopes=ALL_SCOPES):
        return support.grant(self.user, docs=[self.doc], spaces=[self.space], scopes=scopes, label=label,
                             audience=audience)

    def mcp(self, headers, name, args):
        response = self.client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()["result"]
        self.used.add(name)
        return result["structuredContent"], result["isError"]

    def ok(self, headers, name, args):
        value, failed = self.mcp(headers, name, args)
        self.assertFalse(failed, f"{name}: {value}")
        return value

    def words(self, headers, page):
        return self.ok(headers, "mnfz_read_pdf_pages", {"doc_id": self.doc, "start_page": page, "end_page": page})

    def passage(self, page, start, count=4):
        data = server.agent_tools.pdf_page(f"u:{self.user['id']}", self.doc, page)
        return {"doc_id": self.doc, "page": page,
                "quote": " ".join(w["text"] for w in data["words"][start:start + count]),
                "startIdx": start, "endIdx": start + count - 1, "page_fp": data["page_fp"]}

    def test_every_tool_and_two_contributors(self):
        _, first = self.connect("Assistant A")
        _, second = self.connect("Assistant B")
        listed = self.client.post("/mcp", headers=first, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = {t["name"] for t in listed.json()["result"]["tools"]}

        self.ok(first, "mnfz_list_workspaces", {})
        self.ok(first, "mnfz_get_workspace", {"space_id": self.space})
        self.ok(first, "mnfz_search_knowledge", {"query": "page", "doc_id": self.doc})
        self.ok(first, "mnfz_get_chapters", {"doc_id": self.doc})
        self.words(first, 2)
        self.ok(first, "mnfz_resolve_passage", self.passage(2, 4))

        note = {"request_id": rid(), "purpose": "question", "reason": "Check how notes follow words",
                "text": "What keeps this note in place?", "passage": self.passage(2, 4)}
        pinned = self.ok(first, "mnfz_pin_note", note)
        self.assertEqual((pinned["review"], pinned["created"]), ("proposed", True))
        self.assertEqual(self.ok(first, "mnfz_pin_note", note)["id"], pinned["id"])     # idempotent
        self.ok(first, "mnfz_highlight", {"request_id": rid(), "purpose": "evidence", "reason": "Key words",
                                          "passage": self.passage(3, 6), "style": "marker"})
        shape = self.ok(second, "mnfz_draw_callout", {"request_id": rid(), "purpose": "claim", "reason": "Main claim",
                                                      "shape": "underline", "passage": self.passage(4, 8)})
        self.assertTrue(shape["segments"])
        listed_notes = self.ok(second, "mnfz_list_notes", {"doc_id": self.doc})
        self.assertEqual(len(listed_notes["items"]), 3)

        rules = self.ok(first, "mnfz_get_ontology", {})
        self.assertTrue(self.ok(first, "mnfz_get_ontology", {"if_version": rules["version"]})["unchanged"])
        idea = lambda who, name, page, **extra: self.ok(who, "mnfz_kg_upsert_entity", {
            "request_id": rid(), "rules_version": rules["version"], "name": name, "entity_type": "Concept",
            "summary": f"{name} in the book", "evidence": self.passage(page, 9), **extra})
        anchor = idea(first, "Calm Reading", 5, aliases=["القراءة الهادئة"])
        same = idea(second, "القِراءة الهادئة", 6)                     # alias with vowel marks
        self.assertEqual((same["entity_id"], same["merged_existing"]), (anchor["entity_id"], True))
        other = idea(second, "Exact Anchors", 7)
        self.ok(second, "mnfz_kg_add_relation", {
            "request_id": rid(), "rules_version": rules["version"], "from_id": other["entity_id"],
            "relation_type": rules["relation_types"][0], "to_id": anchor["entity_id"],
            "evidence_text": "Anchors support calm reading", "evidence": self.passage(8, 3)})
        graph = self.ok(first, "mnfz_kg_query", {"hops": 1})
        self.assertEqual((len(graph["ideas"]), len(graph["connections"])), (2, 1))
        self.assertLessEqual(len(json.dumps(graph, ensure_ascii=False).encode()), 4096)
        self.assertTrue(self.ok(first, "mnfz_kg_query", {"since_seq": graph["change_seq"]})["unchanged"])
        sources = self.ok(first, "mnfz_get_evidence", {"target_kind": "idea", "target_id": anchor["entity_id"]})
        self.assertEqual({s["author"] for s in sources["items"]}, {"Assistant A", "Assistant B"})

        quote = {k: v for k, v in self.passage(10, 9).items() if k in ("page", "quote", "startIdx", "endIdx")}
        many = self.ok(second, "mnfz_kg_save_many", {
            "request_id": rid(), "rules_version": rules["version"], "doc_id": self.doc,
            "ideas": [{"ref": "c", "name": "Notes stay in place", "entity_type": "Claim", "summary": "A claim", **quote}],
            "connections": [{"from": "c", "relation_type": "SUPPORTS", "to": anchor["entity_id"], "evidence_text": "x",
                             **quote}]})
        self.assertEqual((len(many["saved"]), many["held"]), (2, []))

        self.client.post("/api/notes", json={"id": "sn_reader", "doc_id": self.doc, "page": 9, "text": "Videos on this?"})
        waiting = self.ok(first, "mnfz_read_notes", {"doc_id": self.doc})["items"]
        self.assertEqual([i["note_id"] for i in waiting], ["sn_reader"])
        self.ok(first, "mnfz_answer_note", {"request_id": rid(), "doc_id": self.doc, "note_id": "sn_reader", "text": "Yes"})
        self.assertEqual(self.ok(second, "mnfz_read_notes", {"doc_id": self.doc})["items"], [])

        self.assertEqual(self.used, names, "every advertised tool was exercised")

    def test_http_adapter_adds_a_pdf_once_and_only_with_permission(self):
        _, headers = self.connect("Uploader", "/api/agent")
        data, request_id = build(4), rid()
        post = lambda h, **form: self.client.post("/api/agent/documents", headers=h, data=form,
                                                  files={"file": ("new.pdf", data, "application/pdf")})
        added = post(headers, request_id=request_id).json()
        self.assertEqual((added["has_file"], added["page_count"], added["created"]), (True, 4, True))
        self.assertEqual(post(headers, request_id=request_id).json(), added)
        self.assertIn(added["doc_id"], [d["doc_id"] for d in self.client.get("/user/docs").json()["docs"]])
        read = self.client.post("/api/agent/tools/mnfz_read_pdf_pages", headers=headers,
                                json={"doc_id": added["doc_id"], "start_page": 1, "end_page": 1})
        self.assertEqual(read.status_code, 200, read.text)
        _, reader_only = self.connect("Reader only", "/api/agent", ("books:read",))
        self.assertEqual(post(reader_only, request_id=rid()).status_code, 403)

    def test_removing_a_book_withdraws_it_from_assistants(self):
        other = support.upload(self.client, build(5))
        _, headers = support.grant(self.user, docs=[other], scopes=("books:read",), label="Reader", audience="/api/agent")
        read = lambda: self.client.post("/api/agent/tools/mnfz_read_pdf_pages", headers=headers,
                                        json={"doc_id": other, "start_page": 1, "end_page": 1})
        self.assertEqual(read().status_code, 200)
        self.assertEqual(self.client.delete(f"/user/docs/{other}").status_code, 200)
        self.assertEqual(read().status_code, 404, read().text)
        self.assertNotIn(other, identity.owned_docs(f"u:{self.user['id']}"))

    def test_disconnect_and_expiry_stop_every_route(self):
        grant_id, headers = self.connect("Short", "/api/agent")
        call = lambda: self.client.post("/api/agent/tools/mnfz_list_workspaces", headers=headers, json={})
        self.assertEqual(call().status_code, 200)
        with identity.write_tx() as conn:
            conn.execute("UPDATE grant_tokens SET expires_at=0 WHERE grant_id=?", (grant_id,))
        self.assertEqual(call().status_code, 401)
        grant_id, headers = self.connect("Removed", "/api/agent")
        self.assertEqual(self.client.delete(f"/user/connections/{grant_id}").status_code, 200)
        self.assertEqual(call().status_code, 401)


if __name__ == "__main__":
    unittest.main()
