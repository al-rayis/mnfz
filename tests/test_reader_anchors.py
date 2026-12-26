"""Reader notes get server geometry from the saved PDF; a passage is never guessed."""
import unittest

from fastapi.testclient import TestClient

import app as server
from tests import support
from tests.make_pdfs import build


class ReaderAnchors(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        support.sign_in(self.client)
        self.doc = support.upload(self.client, build(3))

    def save(self, **note):
        body = {"doc_id": self.doc, "page": 2, "text": "mine", **note}
        response = self.client.post("/api/notes", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["note"]

    def words(self, start, end, page=2):
        data = server.agent_web.agent_tools.pdf_page
        owner = f"u:{self.client.get('/auth/me').json()['user']['id']}"
        return " ".join(w["text"] for w in data(owner, self.doc, page)["words"][start:end + 1])

    def test_word_range_gets_box_rects_and_fingerprint(self):
        note = self.save(id="sn_exact", startIdx=4, endIdx=6, quote=self.words(4, 6))
        self.assertEqual(note["anchor_state"], "resolved")
        self.assertEqual((len(note["bbox"]), len(note["rects"])), (4, 1))
        self.assertTrue(note["page_fp"])

    def test_wrong_quote_is_left_for_the_reader(self):
        note = self.save(id="sn_wrong", startIdx=4, endIdx=6, quote="words that are not there")
        self.assertEqual(note["anchor_state"], "needs_selection")
        self.assertIsNone(note["bbox"])

    def test_legacy_note_without_words_is_untouched_then_reconnects(self):
        note = self.save(id="sn_legacy")
        self.assertEqual((note["anchor_state"], note["startIdx"]), ("legacy", None))
        note = self.save(id="sn_legacy", startIdx=4, endIdx=6, quote=self.words(4, 6))
        self.assertEqual(note["anchor_state"], "resolved")

    def test_quote_only_note_is_placed_when_unambiguous(self):
        note = self.save(id="sn_quote", quote=self.words(0, 3))          # the heading occurs once
        self.assertEqual((note["anchor_state"], note["startIdx"], note["endIdx"]), ("resolved", 0, 3))
        vague = self.save(id="sn_vague", quote=self.words(4, 4))          # one word that repeats on the page
        self.assertEqual((vague["anchor_state"], vague["startIdx"]), ("needs_selection", None))

    def test_moving_a_note_recomputes_its_geometry(self):
        first = self.save(id="sn_move", startIdx=4, endIdx=6, quote=self.words(4, 6))
        second = self.save(id="sn_move", startIdx=20, endIdx=22, quote=self.words(20, 22))
        self.assertEqual(second["anchor_state"], "resolved")
        self.assertNotEqual(first["bbox"], second["bbox"])


if __name__ == "__main__":
    unittest.main()
