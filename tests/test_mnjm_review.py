"""The reader reviews suggested ideas and connections; assistants stop seeing what was put away."""
import unittest
import uuid

from fastapi.testclient import TestClient

import app as server
from tests import support
from tests.make_pdfs import build


class MnjmReview(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client, f"mnjm-{self._testMethodName}")
        self.doc = support.upload(self.client, build(3))
        _, self.headers = support.grant(self.user, docs=[self.doc], scopes=("books:read", "mnjm:read", "mnjm:suggest"),
                                        label="Helper", audience="/api/agent")
        rules = self.tool("mnfz_get_ontology")
        data = server.agent_tools.pdf_page(f"u:{self.user['id']}", self.doc, 1)
        cite = {"doc_id": self.doc, "page": 1, "startIdx": 4, "endIdx": 6, "page_fp": data["page_fp"],
                "quote": " ".join(w["text"] for w in data["words"][4:7])}
        add = lambda name: self.tool("mnfz_kg_upsert_entity", request_id=str(uuid.uuid4()), rules_version=rules["version"],
                                     name=name, entity_type="Concept", summary=name, evidence=cite)["entity_id"]
        self.a, self.b = add("Alpha idea"), add("Beta idea")
        self.edge = self.tool("mnfz_kg_add_relation", request_id=str(uuid.uuid4()), rules_version=rules["version"],
                              from_id=self.a, to_id=self.b, relation_type=rules["relation_types"][0],
                              evidence_text="linked", evidence=cite)["edge_id"]

    def tool(self, tool_name, **args):
        response = TestClient(server.app).post(f"/api/agent/tools/{tool_name}", headers=self.headers, json=args)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def review(self, kind, item, action, client=None):
        return (client or self.client).post(f"/user/mnjm/{kind}/{item}/review", json={"action": action})

    def ids(self):
        graph = self.client.get("/api/kg/graph").json()["graph"]
        return {e["id"] for e in graph["entities"]}, {e["id"] for e in graph["edges"]}

    def test_sources_show_quote_author_and_page(self):
        sources = self.client.get(f"/user/mnjm/ideas/{self.a}/sources").json()["sources"]
        self.assertEqual((sources[0]["author"], sources[0]["page"], sources[0]["available"]), ("Helper", 1, True))
        self.assertTrue(sources[0]["quote"])

    def test_dismissed_ideas_leave_both_views_and_can_return(self):
        self.assertEqual(self.review("connections", self.edge, "dismiss").status_code, 200)
        self.assertEqual(self.ids(), ({self.a, self.b}, set()))
        self.review("ideas", self.b, "dismiss")
        self.assertEqual(self.ids()[0], {self.a})
        self.assertEqual([i["id"] for i in self.tool("mnfz_kg_query")["ideas"]], [self.a])
        self.assertEqual([i["id"] for i in self.client.get("/user/mnjm/hidden").json()["ideas"]], [self.b])
        self.review("ideas", self.b, "restore")
        self.assertEqual(self.ids()[0], {self.a, self.b})

    def test_only_the_owner_reviews(self):
        other = TestClient(server.app)
        support.sign_in(other, "mnjm-stranger")
        self.assertEqual(self.review("ideas", self.a, "dismiss", other).status_code, 404)
        assistant = TestClient(server.app)
        self.assertIn(assistant.post(f"/user/mnjm/ideas/{self.a}/review", headers=self.headers,
                                     json={"action": "verify"}).status_code, (401, 403))
        self.assertEqual(self.review("ideas", self.a, "erase").status_code, 422)


if __name__ == "__main__":
    unittest.main()
