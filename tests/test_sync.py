"""Library cap, drawing sync and concurrent note edits."""
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import app as server
import auth
from tests import support
from tests.make_pdfs import build


class Sync(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client, f"sync-{self._testMethodName}")
        self.pdf = build(2)
        self.doc = support.upload(self.client, self.pdf)

    def test_full_library_refuses_new_books_and_keeps_old_ones(self):
        with mock.patch.object(auth, "MAX_USER_CLOUD_PDFS", 1):
            response = self.client.post("/extract", files={"file": ("b.pdf", build(3), "application/pdf")})
            self.assertEqual(response.status_code, 200)          # still readable on this device
            self.assertEqual(response.headers["x-mnfz-saved"], "library-full")
            again = self.client.post("/extract", files={"file": ("a.pdf", self.pdf, "application/pdf")})
            self.assertEqual(again.headers["x-mnfz-saved"], "saved")   # a book already saved is fine
        self.assertIsNotNone(auth.read_user_pdf_file(self.user["id"], self.doc))
        self.assertEqual([d["doc_id"] for d in auth.get_user_docs(self.user["id"])], [self.doc])

    def ink(self, **body):
        return self.client.post("/api/ink/sync", json={"doc_id": self.doc, **body})

    def test_drawings_merge_across_devices_and_deletions_stick(self):
        stroke = lambda i: {"id": f"ink_{i}", "page": 1, "color": "#C62828", "width": 2, "points": [[0.1, 0.2], [0.3, 0.4]]}
        self.ink(add=[stroke(1)])
        merged = self.ink(add=[stroke(2)]).json()["strokes"]
        self.assertEqual({s["id"] for s in merged}, {"ink_1", "ink_2"})
        self.ink(remove=["ink_1"])
        again = self.ink(add=[stroke(1)]).json()["strokes"]       # an offline device replays it
        self.assertEqual([s["id"] for s in again], ["ink_2"])
        other = TestClient(server.app)
        support.sign_in(other, "sync-stranger")
        self.assertEqual(other.post("/api/ink/sync", json={"doc_id": self.doc}).json()["strokes"], [])
        for bad in ({"points": [[9, 9]]}, {"color": "url(x)"}, {"id": "a b"}):
            self.assertEqual(self.ink(add=[{**stroke(3), **bad}]).status_code, 422, bad)

    def notes(self, *items):
        response = self.client.post("/api/notes/sync", json={"doc_id": self.doc, "notes": [
            {"doc_id": self.doc, "page": 1, **item} for item in items]})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_stale_edit_keeps_both_versions_and_clean_notes_are_not_written(self):
        first = self.notes({"id": "sn_c", "text": "one"})["notes"][0]
        second = self.notes({"id": "sn_c", "text": "from the laptop", "rev": first["rev"], "dirty": True})["notes"][0]
        self.assertEqual(second["rev"], first["rev"] + 1)
        stale = self.notes({"id": "sn_c", "text": "from the phone", "rev": first["rev"], "dirty": True})
        self.assertEqual(len(stale["conflicts"]), 1)
        self.assertEqual(sorted(n["text"] for n in stale["notes"]), ["from the laptop", "from the phone"])
        pulled = self.notes({"id": "sn_c", "text": "old cache", "rev": first["rev"], "dirty": False})
        self.assertIn("from the laptop", [n["text"] for n in pulled["notes"]])
        self.assertNotIn("old cache", [n["text"] for n in pulled["notes"]])
        self.assertTrue(self.client.get("/user/changes").json()["changes"])


if __name__ == "__main__":
    unittest.main()
