"""What a second assistant needs to build on the first one's ideas."""
import os
import tempfile
import unittest
from unittest import mock

import fitz
from fastapi.testclient import TestClient

import app as server
import auth
from tests import support


def book(extra="") -> bytes:
    doc = fitz.open()
    doc.new_page().insert_text((60, 90), "A tidal garden is a planted strip. A sea wall is a barrier. " + extra)
    return doc.tobytes()


class Sharing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for patch in (mock.patch.object(auth, "DB_PATH", os.path.join(self.tmp.name, "t.db")),
                      mock.patch.dict(os.environ, {"MNFZ_FEATURE_SHARE": "1"})):
            patch.start()
            self.addCleanup(patch.stop)
        auth.init_db()
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client)
        self.doc = support.upload(self.client, book())
        self.other = support.upload(self.client, book("Second book."))
        self.out = support.external()
        self.a, self.b = (support.grant(self.user, docs=[self.doc, self.other], label=n)[1] for n in "AB")
        self.rules = self.tool(self.a, "mnfz_get_ontology")

    def tool(self, headers, tool, **args):
        return support.tool(self.out, headers, tool, args)

    def idea(self, headers, name, quote="A tidal garden is a planted strip", doc=None, **extra):
        return self.tool(headers, "mnfz_kg_upsert_entity", request_id=support.request_id(), name=name,
                         rules_version=self.rules["version"], entity_type="Concept", summary=name,
                         evidence=support.passage(doc or self.doc, 1, quote), **extra)

    def test_every_built_in_word_is_explained_and_the_version_is_unchanged(self):
        self.assertEqual(set(self.rules["meanings"]), {*auth.CORE_KG_ENTITY_TYPES, *auth.CORE_KG_RELATION_TYPES})
        with mock.patch.dict(os.environ, {"MNFZ_FEATURE_SHARE": "0"}):
            plain = self.tool(self.a, "mnfz_get_ontology")
        self.assertEqual((plain["version"], "meanings" in plain), (self.rules["version"], False))

    def test_a_name_added_by_the_second_assistant_reaches_the_same_idea(self):
        first = self.idea(self.a, "Tidal garden", aliases=["Living shore"])
        self.idea(self.b, "Living shore", aliases=["Planted beach"])
        third = self.idea(self.a, "Planted beach")
        self.assertEqual((third["entity_id"], third["merged_existing"]), (first["entity_id"], True))

    def test_only_news_is_returned_with_its_author(self):
        garden = self.idea(self.a, "Tidal garden")
        self.idea(self.a, "Harbour")
        seen = self.tool(self.a, "mnfz_kg_query")["change_seq"]
        wall = self.idea(self.b, "Sea wall", "A sea wall is a barrier")
        news = self.tool(self.a, "mnfz_kg_query", since_seq=seen)
        self.assertEqual([(i["name"], i["by"]) for i in news["ideas"]], [("Sea wall", "B")])
        self.tool(self.b, "mnfz_kg_add_relation", request_id=support.request_id(), from_id=wall["id"], to_id=garden["id"],
                  rules_version=self.rules["version"], relation_type="EXTENDS", evidence_text="x",
                  evidence=support.passage(self.doc, 1, "A sea wall is a barrier"))
        linked = self.tool(self.a, "mnfz_kg_query", since_seq=news["change_seq"])
        self.assertEqual({i["name"] for i in linked["ideas"]}, {"Sea wall", "Tidal garden"})
        self.assertEqual(len(linked["connections"]), 1)
        self.assertTrue(self.tool(self.a, "mnfz_kg_query", since_seq=linked["change_seq"])["unchanged"])

    def test_news_stays_inside_the_books_the_reader_allowed(self):
        seen = self.idea(self.a, "Tidal garden")["change_seq"]
        self.idea(self.a, "Secret", doc=self.other)
        limited = support.grant(self.user, docs=[self.doc], label="C")[1]
        self.assertEqual(self.tool(limited, "mnfz_kg_query", since_seq=seen)["ideas"], [])

    def test_ideas_saved_together_reach_the_next_assistant_as_news(self):
        garden = self.idea(self.a, "Tidal garden", aliases=["Living shore"])
        seen = self.tool(self.a, "mnfz_kg_query")["change_seq"]
        at = {"page": 1, "quote": "A tidal garden is a planted strip"}
        saved = self.tool(self.b, "mnfz_kg_save_many", request_id=support.request_id(), doc_id=self.doc,
                          rules_version=self.rules["version"], ideas=[
                              {"ref": "g", "name": "Living shore", "aliases": ["Tidal garden"], "entity_type": "Concept",
                               "summary": "Another wording.", **at},
                              {"ref": "w", "name": "Sea wall", "entity_type": "Concept", "summary": "A barrier.",
                               "page": 1, "quote": "A sea wall is a barrier"}],
                          connections=[{"from": "w", "relation_type": "EXTENDS", "to": "g", "evidence_text": "x", **at}])
        self.assertEqual((saved["held"], saved["saved"][0]["id"]), ([], garden["entity_id"]))
        news = self.tool(self.a, "mnfz_kg_query", since_seq=seen)
        self.assertEqual({(i["name"], i["by"], i["summary"]) for i in news["ideas"]},
                         {("Tidal garden", "A", "Tidal garden"), ("Sea wall", "B", "A barrier.")})
        self.assertEqual(len(news["connections"]), 1)


if __name__ == "__main__":
    unittest.main()
