"""Suggestion rules: schemas, receipts, density, protection of reader work, regions and aliases."""
import os
import tempfile
import threading
import unittest

import fitz
from fastapi.testclient import TestClient

import agent_tools
import app as server
import auth
import identity
from errors import ApiError
from tests import support

WORDS = ["river", "stone", "cloud", "maple", "lantern", "harbor", "meadow", "copper", "violet", "ember"]


def book() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    for n in range(6):                      # 60 distinct words
        page.insert_text((60, 90 + 24 * n), " ".join(f"{w}{n}" for w in WORDS), fontsize=10)
    doc.new_page().insert_text((60, 90), "Short page with only a few words here to mark.")
    return doc.tobytes()


class Tools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = auth.DB_PATH
        auth.DB_PATH = os.path.join(self.tmp.name, "t.db")
        auth.init_db()
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client)
        self.doc = support.upload(self.client, book())
        self.grant_id, self.a = support.grant(self.user, docs=[self.doc], label="A")
        self.out = support.external()

    def tearDown(self):
        auth.DB_PATH = self.old
        self.tmp.cleanup()

    def pin(self, quote, text="Why does this matter?", page=1, **extra):
        return support.tool(self.out, self.a, "mnfz_pin_note",
                            support.note(self.doc, page, quote, text, **extra))

    def marks(self):
        return self.client.get(f"/api/notes?doc_id={self.doc}").json()["notes"]

    def test_schema_rejects_unknown_fields_strings_as_numbers_and_owner_claims(self):
        base = support.note(self.doc, 1, "river0 stone0", "text")
        for bad in ({**base, "owner": "u:2"}, {**base, "review": "verified"},
                    {**base, "passage": {**base["passage"], "page": "1"}},
                    {**base, "passage": {**base["passage"], "page": 1.5}},
                    {**base, "text": "x" * 481}, {**base, "request_id": "abc"}):
            res = support.tool(self.out, self.a, "mnfz_pin_note", bad)
            self.assertEqual(res["error"]["code"], "INVALID_INPUT", bad)
        self.assertEqual(self.marks(), [])

    def test_no_floating_or_repeating_notes(self):
        flat = support.tool(self.out, self.a, "mnfz_pin_note", {"text": "floating"})
        self.assertFalse(flat["ok"])
        flat = support.tool(self.out, self.a, "mnfz_pin_note", {
            "doc_id": self.doc, "page": 1, "text": "no quote", "request_id": support.request_id(),
            "purpose": "claim"})
        self.assertEqual(flat["error"]["code"], "QUOTE_REQUIRED")
        self.assertEqual(self.pin("river0 stone0", "River0, stone0!")["error"]["code"], "INVALID_INPUT")
        self.assertEqual(self.marks(), [])

    def test_retry_returns_the_same_mark_and_reused_id_conflicts(self):
        args = support.note(self.doc, 1, "river0 stone0", "First thought")
        first = support.tool(self.out, self.a, "mnfz_pin_note", args)
        again = support.tool(self.out, self.a, "mnfz_pin_note", args)
        self.assertEqual(first, again)
        changed = support.tool(self.out, self.a, "mnfz_pin_note", {**args, "text": "Different"})
        self.assertEqual(changed["error"]["code"], "REQUEST_CONFLICT")
        duplicate = self.pin("river0 stone0", "First thought")
        self.assertEqual((duplicate["id"], duplicate["created"]), (first["id"], False))
        self.assertEqual(len(self.marks()), 1)

    def test_density_limits_hold_under_concurrency_and_dismissal_frees_a_slot(self):
        principal = identity.authenticate(self.a["Authorization"][7:], ("https://mnfz.tech/mcp",))
        codes = []

        def write(n):
            try:
                agent_tools.call(principal, "mnfz_pin_note",
                                 support.note(self.doc, 1, f"river{n} stone{n}", f"Point {n}"))
                codes.append("OK")
            except ApiError as err:
                codes.append(err.code)
        threads = [threading.Thread(target=write, args=(n,)) for n in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(codes), ["DENSITY_LIMIT"] * 3 + ["OK"] * 3)
        first = self.marks()[0]["id"]
        self.assertEqual(self.client.post(f"/user/notes/{first}/review", json={"action": "dismiss"}).status_code, 200)
        self.assertTrue(self.pin("lantern5 harbor5", "A fresh point")["ok"])

    def test_coverage_caps_and_short_pages(self):
        long_span = " ".join(f"{w}0" for w in WORDS) + " river1 stone1 cloud1"
        self.assertEqual(self.pin(long_span)["error"]["code"], "DENSITY_LIMIT", "over 20% of the page")
        self.assertTrue(self.pin("Short page with only", page=2)["ok"])
        self.assertEqual(self.pin("words here", "Another", page=2)["error"]["code"], "DENSITY_LIMIT")

    def test_reader_marks_survive_and_sync_cannot_overwrite_assistant_rows(self):
        mine = self.client.post("/api/notes", json={
            "id": "sn_mine", "doc_id": self.doc, "page": 1, "text": "my own", "quote": "river0 stone0",
            "startIdx": 0, "endIdx": 1}).json()["note"]
        pinned = self.pin("river0 stone0", "Assistant view")
        self.assertTrue(pinned["ok"], "a reader mark neither blocks nor is replaced")
        self.client.post("/api/notes/sync", json={"doc_id": self.doc, "notes": [
            {"id": pinned["id"], "page": 1, "text": "tampered", "quote": "x"}]})
        texts = {n["id"]: n["text"] for n in self.marks()}
        self.assertEqual(texts, {mine["id"]: "my own", pinned["id"]: "Assistant view"})

    def test_private_reader_notes_need_their_own_permission(self):
        self.client.post("/api/notes", json={"doc_id": self.doc, "page": 1, "text": "private thought"})
        _, limited = support.grant(self.user, docs=[self.doc], scopes=support.READ)
        listed = support.tool(self.out, limited, "mnfz_list_notes", {"doc_id": self.doc})
        self.assertEqual(listed["items"], [])
        denied = support.tool(self.out, limited, "mnfz_list_notes", {"doc_id": self.doc, "origin": "reader"})
        self.assertEqual(denied["error"]["code"], "SCOPE_REQUIRED")
        self.assertEqual(len(support.tool(self.out, self.a, "mnfz_list_notes", {"doc_id": self.doc})["items"]), 1)

    def test_shapes_and_one_use_region_selection(self):
        base = {"purpose": "evidence", "reason": "Shows the figure"}
        shape = support.tool(self.out, self.a, "mnfz_draw_callout", {
            **base, "request_id": support.request_id(), "shape": "underline",
            "passage": support.passage(self.doc, 1, "cloud2 maple2")})
        self.assertTrue(shape["ok"], shape)
        self.assertEqual(len(shape["segments"]), 1)
        data = agent_tools.pdf_page(f"u:{self.user['id']}", self.doc, 2)
        region = {"doc_id": self.doc, "page": 2, "page_fp": data["page_fp"], "label": "Figure",
                  "selection_id": "made-up-id"}
        args = {**base, "request_id": support.request_id(), "shape": "box", "region": region}
        self.assertEqual(support.tool(self.out, self.a, "mnfz_draw_callout", args)["error"]["code"],
                         "INVALID_GEOMETRY")
        chosen = self.client.post("/user/selections", json={
            "grant_id": self.grant_id, "doc_id": self.doc, "page": 2, "bbox": [0.2, 0.5, 0.3, 0.2]}).json()
        region["selection_id"] = chosen["selection_id"]
        boxed = support.tool(self.out, self.a, "mnfz_draw_callout", args)
        self.assertTrue(boxed["ok"], boxed)
        self.assertEqual(boxed["anchor"]["bbox"], [0.2, 0.5, 0.3, 0.2])
        self.assertEqual(support.tool(self.out, self.a, "mnfz_draw_callout", args), boxed, "replay, not reuse")
        fresh = {**args, "request_id": support.request_id()}
        self.assertEqual(support.tool(self.out, self.a, "mnfz_draw_callout", fresh)["error"]["code"],
                         "INVALID_GEOMETRY")

    def test_alias_conflict_stale_rules_and_hidden_evidence(self):
        rules = support.tool(self.out, self.a, "mnfz_get_ontology")

        def idea(name, aliases=(), headers=None, doc=None, **extra):
            return support.tool(self.out, headers or self.a, "mnfz_kg_upsert_entity", {
                "request_id": support.request_id(), "rules_version": rules["version"], "name": name,
                "entity_type": "Concept", "summary": f"About {name}", "aliases": list(aliases),
                "evidence": support.passage(doc or self.doc, 1, "river0 stone0"), **extra})
        one, two = idea("Alpha"), idea("Beta")
        self.assertEqual(idea("Alpha", ["Beta"])["error"]["code"], "ALIAS_CONFLICT")
        self.assertEqual(idea("alpha")["entity_id"], one["entity_id"])
        self.assertNotEqual(two["entity_id"], one["entity_id"])
        self.assertEqual(idea("Gamma", rules_version="old")["error"]["code"], "REV_CONFLICT")
        other = support.upload(self.client, server._build_sample_pdf("en"), "other.pdf")
        _, b = support.grant(self.user, docs=[other], label="B")
        self.assertEqual(support.tool(self.out, b, "mnfz_kg_query", {"query": "Alpha"})["ideas"], [])
        hidden = support.tool(self.out, b, "mnfz_get_evidence",
                              {"target_kind": "idea", "target_id": one["entity_id"]})
        self.assertEqual(hidden["items"], [])


if __name__ == "__main__":
    unittest.main()
