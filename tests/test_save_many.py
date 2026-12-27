"""The tool for saving many ideas at once: one bad item never costs the good ones."""
import os
import tempfile
import unittest
from unittest import mock

import fitz
from fastapi.testclient import TestClient

import app as server
import auth
from tests import support


def book() -> bytes:
    doc = fitz.open()
    doc.new_page().insert_text((60, 90), "Drift tagging extends the peg-line method. Sand moves at night.")
    doc.new_page().insert_text((60, 90), "Nothing here is about measuring.")
    doc.new_page().insert_text((60, 90), "Sand moves at night. Birds sleep at night.")
    return doc.tobytes()


def idea(ref, name, quote="Drift tagging extends the peg-line method", **extra):
    return {"ref": ref, "name": name, "entity_type": "Method", "summary": name, "page": 1, "quote": quote, **extra}


def link(a, b, quote="Drift tagging extends the peg-line method", **extra):
    return {"from": a, "to": b, "relation_type": "EXTENDS", "evidence_text": "It adds to it.", "page": 1,
            "quote": quote, **extra}


class SaveMany(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for patch in (mock.patch.object(auth, "DB_PATH", os.path.join(self.tmp.name, "t.db")),
                      mock.patch.dict(os.environ, {"MNFZ_FEATURE_COLLECT": "1"})):
            patch.start()
            self.addCleanup(patch.stop)
        auth.init_db()
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client)
        self.doc = support.upload(self.client, book())
        self.headers = support.grant(self.user, docs=[self.doc])[1]
        self.out = support.external()
        self.rules = self.tool("mnfz_get_ontology")["version"]

    def tool(self, name, headers=None, **args):
        return support.tool(self.out, headers or self.headers, name, args)

    def save(self, ideas=(), connections=(), request_id=None, **extra):
        return self.tool("mnfz_kg_save_many", **{
            "request_id": request_id or support.request_id(), "rules_version": self.rules, "doc_id": self.doc,
            "ideas": list(ideas), "connections": list(connections), **extra})

    def codes(self, res):
        return {h["item"]: h["code"] for h in res["held"]}

    def test_good_items_are_saved_as_suggestions_and_bad_ones_come_back(self):
        res = self.save([idea("d", "Drift tagging"), idea("p", "Peg-line method"),
                         idea("x", "Drift tagging again", "words that are not in the book, drift tagging again"),
                         idea("y", "Coral reef", "Sand moves at night"),
                         idea("z", "Drift tagging", page=2), idea("t", "Drift tagging", entity_type="Person")],
                        [link("d", "p"), link("x", "p"), link("d", "p", "sand moves in the morning"),
                         link("d", "p", relation_type="LIKES")])
        self.assertEqual([s["item"] for s in res["saved"]], ["d", "p", "connection 1"])
        self.assertEqual(self.codes(res), {
            "x": "QUOTE_NOT_FOUND", "y": "QUOTE_OFF_TOPIC", "z": "QUOTE_NOT_FOUND", "t": "TYPE_NOT_ALLOWED",
            "connection 2": "NOT_FOUND", "connection 3": "QUOTE_NOT_FOUND", "connection 4": "TYPE_NOT_ALLOWED"})
        seen = self.tool("mnfz_kg_query")
        self.assertEqual({i["name"] for i in seen["ideas"]}, {"Drift tagging", "Peg-line method"})
        self.assertEqual({i["review"] for i in seen["ideas"] + seen["connections"]}, {"proposed"})

    def test_sending_twice_writes_once_and_saved_ids_can_be_connected_later(self):
        request = support.request_id()
        ideas, links = [idea("d", "Drift tagging"), idea("p", "Peg-line method")], [link("d", "p")]
        first = self.save(ideas, links, request)
        self.assertEqual(self.save(ideas, links, request), first)
        ids = {s["item"]: s["id"] for s in first["saved"]}
        later = self.save(connections=[link(ids["p"], ids["d"])])
        self.assertEqual(later["held"], [])
        self.assertEqual(len(self.tool("mnfz_kg_query")["connections"]), 2)

    def test_a_repeated_quote_comes_back_with_the_places_to_choose_from(self):
        res = self.save([idea("n", "Night", "at night", entity_type="Claim", page=3)])
        self.assertEqual(self.codes(res), {"n": "AMBIGUOUS_QUOTE"})
        spot = res["held"][0]["candidates"][1]
        res = self.save([idea("n", "Night", "at night", entity_type="Claim", page=3, startIdx=spot["startIdx"],
                              endIdx=spot["endIdx"])])
        self.assertEqual((len(res["saved"]), res["held"]), (1, []))

    def test_limits_permissions_and_switch(self):
        too_many = self.save([idea(f"i{n}", "Drift tagging") for n in range(41)])
        self.assertEqual(too_many["error"]["code"], "INVALID_INPUT")
        self.assertEqual(self.save(rules_version="old")["error"]["code"], "REV_CONFLICT")
        other = support.upload(self.client, book() + b"\n% other")
        self.assertEqual(self.save(doc_id=other)["error"]["code"], "BOOK_UNAVAILABLE")
        reader = support.grant(self.user, docs=[self.doc], scopes=["books:read", "mnjm:read"])[1]
        refused = self.tool("mnfz_kg_save_many", reader, request_id=support.request_id(), rules_version=self.rules,
                            doc_id=self.doc)
        self.assertEqual(refused["error"]["code"], "SCOPE_REQUIRED")
        with mock.patch.dict(os.environ, {"MNFZ_FEATURE_COLLECT": "0"}):
            self.assertEqual(self.save([idea("d", "Drift tagging")])["error"]["code"], "NOT_FOUND")
            names = {t["name"] for t in support.rpc(self.out, self.headers, "tools/list").json()["result"]["tools"]}
            self.assertNotIn("mnfz_kg_save_many", names)


if __name__ == "__main__":
    unittest.main()
