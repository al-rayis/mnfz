"""An assistant visits a book, reads the reader's notes and answers under them."""
import os
import tempfile
import unittest

from fastapi.testclient import TestClient

import agent_tools
import app as server
import auth
from tests import make_scenarios, support

VIDEO = {"title": "Spacing explained", "url": "https://www.youtube.com/watch?v=abc123", "kind": "video",
         "why": "Short", "group": "Start here"}


class Answers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = auth.DB_PATH
        auth.DB_PATH = os.path.join(self.tmp.name, "t.db")
        auth.init_db()
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client)
        self.owner = f"u:{self.user['id']}"
        self.pdf = make_scenarios.learning()
        self.doc = support.upload(self.client, self.pdf)
        self.client.post(f"/api/docs/{self.doc}/chapters", json={"chapters": [
            {"seq": n, "title": title, "page": n + 1, "level": 1} for n, (title, _) in enumerate(make_scenarios.LEARNING)]})
        self.grant_id, self.a = support.grant(self.user, docs=[self.doc], label="Study helper")
        self.out = support.external()

    def tearDown(self):
        auth.DB_PATH = self.old
        self.tmp.cleanup()

    def write(self, note_id, page, text, start=None, end=None, doc=None, **extra):
        quote = ""
        if start is not None:
            words = agent_tools.pdf_page(self.owner, doc or self.doc, page)["words"]
            quote = " ".join(w["text"] for w in words[start:end + 1])
        res = self.client.post("/api/notes", json={"id": note_id, "doc_id": doc or self.doc, "page": page, "text": text,
                                                   "quote": quote, "startIdx": start, "endIdx": end, **extra})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["note"]

    def visit(self, headers=None, **args):
        return support.tool(self.out, headers or self.a, "mnfz_read_notes", {"doc_id": self.doc, **args})

    def answer(self, note_id, text="Here you go", headers=None, **extra):
        return support.tool(self.out, headers or self.a, "mnfz_answer_note", {
            "request_id": support.request_id(), "doc_id": self.doc, "note_id": note_id, "text": text, **extra})

    def shown(self):
        return {n["id"]: n for n in self.client.get(f"/api/notes?doc_id={self.doc}").json()["notes"]}

    def test_a_visit_shows_the_whole_note_its_passage_section_and_surroundings(self):
        long = "YouTube videos for this section, please. " + "More detail here. " * 20
        self.write("sn_ask", 2, long, 4, 8)
        self.write("sn_mark", 3, "", 5, 9)
        self.write("sn_loose", 1, "Is there a simple summary of this page?")
        seen = self.visit()
        self.assertEqual(seen["counts"], {"notes": 2, "highlights": 1, "waiting": 3})
        self.assertEqual([i["note_id"] for i in seen["items"]], ["sn_loose", "sn_ask", "sn_mark"])
        loose, ask, mark = seen["items"]
        self.assertEqual(ask["note"].strip(), long.strip())
        self.assertEqual(ask["section"], {"title": "Chapter 2: Spaced repetition", "start_page": 2, "end_page": 2})
        self.assertTrue(ask["passage"])
        self.assertIn("Leitner", ask["context"])
        self.assertIn("forgetting curve", loose["context"])
        self.assertEqual((mark["kind"], mark["note"]), ("highlight", ""))

    def test_an_answer_sits_on_the_note_and_the_note_stops_waiting(self):
        before = self.write("sn_ask", 2, "YouTube videos for this section", 4, 8)
        done = self.answer("sn_ask", "Two good ones", resources=[VIDEO, VIDEO])
        self.assertTrue(done["ok"], done)
        self.assertIn("note=sn_ask", done["deep_link"])
        rows = self.shown()
        saved, mine = rows[done["id"]], rows["sn_ask"]
        self.assertEqual((saved["parent_id"], saved["kind"], saved["origin"], saved["author"], saved["review"]),
                         ("sn_ask", "answer", "assistant", "Study helper", "proposed"))
        self.assertEqual((saved["startIdx"], saved["endIdx"], saved["page"]), (4, 8, 2))
        self.assertEqual(saved["geometry"]["resources"], [VIDEO], "the same link twice is kept once")
        self.assertEqual((mine["text"], mine["rev"]), (before["text"], before["rev"]), "the reader's note is untouched")
        self.assertEqual(self.visit()["items"], [])
        again = self.visit(show="all")["items"][0]
        self.assertEqual((again["state"], again["answers"][0]["links"]), ("answered", [VIDEO["url"]]))

    def test_rewriting_the_note_asks_again_and_dismissing_does_not(self):
        self.write("sn_ask", 2, "Videos please", 4, 8)
        first = self.answer("sn_ask")
        self.client.post(f"/user/notes/{first['id']}/review", json={"action": "dismiss"})
        self.assertEqual(self.visit()["items"], [], "a declined answer is not offered again")
        self.assertEqual(self.visit(show="all")["items"][0]["state"], "declined")
        self.write("sn_ask", 2, "Papers instead of videos", 4, 8)
        self.assertEqual(self.visit()["items"][0]["state"], "waiting")

    def test_retries_repeats_and_the_limit(self):
        self.write("sn_ask", 2, "Videos please", 4, 8)
        args = {"request_id": support.request_id(), "doc_id": self.doc, "note_id": "sn_ask", "text": "One"}
        first = support.tool(self.out, self.a, "mnfz_answer_note", args)
        self.assertEqual(support.tool(self.out, self.a, "mnfz_answer_note", args), first)
        same = self.answer("sn_ask", "One")
        self.assertEqual((same["id"], same["created"]), (first["id"], False))
        self.assertTrue(self.answer("sn_ask", "Two")["created"])
        self.assertTrue(self.answer("sn_ask", "Three")["created"])
        self.assertEqual(self.answer("sn_ask", "Four")["error"]["code"], "DENSITY_LIMIT")
        pinned = support.tool(self.out, self.a, "mnfz_pin_note", support.note(
            self.doc, 2, " ".join(w["text"] for w in agent_tools.pdf_page(self.owner, self.doc, 2)["words"][20:24]), "Mine"))
        self.assertTrue(pinned["ok"], "answers the reader asked for do not use up the page's suggestions")

    def test_only_plain_public_links(self):
        self.write("sn_ask", 2, "Videos please", 4, 8)
        for url in ("javascript:alert(1)", "http://example.org/a", "https://user:pw@example.org/", "https://localhost/a",
                    "https://127.0.0.1/admin", "https://example.org:8443/x", "https://exa mple.org/", "data:text/html,hi123",
                    'https://example.org/"><script>', "https://[::1]/abcdef"):
            res = self.answer("sn_ask", resources=[{**VIDEO, "url": url}])
            self.assertEqual(res.get("error", {}).get("code"), "INVALID_INPUT", url)
        self.assertEqual(list(self.shown()), ["sn_ask"])
        for url in ("https://ar.wikipedia.org/wiki/%D8%B7", "https://youtu.be/abc?t=10&x=1#top"):
            self.assertTrue(self.answer("sn_ask", url, resources=[{**VIDEO, "url": url}])["ok"], url)
            self.client.post(f"/user/notes/{next(i for i in self.shown() if i != 'sn_ask')}/review", json={"action": "dismiss"})

    def test_permissions_books_and_accounts(self):
        self.write("sn_ask", 2, "Private question", 4, 8)
        _, reads = support.grant(self.user, docs=[self.doc], scopes=["books:read", "notes:read"])
        _, marks = support.grant(self.user, docs=[self.doc], scopes=["books:read", "annotations:suggest"])
        self.assertEqual(self.visit(marks)["error"]["code"], "SCOPE_REQUIRED")
        self.assertEqual(self.answer("sn_ask", headers=marks)["error"]["code"], "SCOPE_REQUIRED")
        self.assertEqual(self.answer("sn_ask", headers=reads)["error"]["code"], "SCOPE_REQUIRED")
        names = lambda h: {t["name"] for t in support.rpc(self.out, h, "tools/list").json()["result"]["tools"]}
        self.assertNotIn("mnfz_answer_note", names(marks) | names(reads))
        self.assertLessEqual({"mnfz_read_notes", "mnfz_answer_note"}, names(self.a))
        other = support.upload(self.client, make_scenarios.arabic(), "other.pdf")
        _, elsewhere = support.grant(self.user, docs=[other])
        self.assertEqual(self.visit(elsewhere)["error"]["code"], "BOOK_UNAVAILABLE")
        stranger = TestClient(server.app)
        user_b = support.sign_in(stranger, "b")
        self.assertEqual(support.upload(stranger, self.pdf), self.doc)
        _, b = support.grant(user_b, docs=[self.doc])
        self.assertEqual(self.visit(b)["items"], [])
        self.assertEqual(self.answer("sn_ask", headers=b)["error"]["code"], "NOT_FOUND")

    def test_assistant_text_is_never_a_request(self):
        pinned = support.tool(self.out, self.a, "mnfz_pin_note", support.note(
            self.doc, 2, " ".join(w["text"] for w in agent_tools.pdf_page(self.owner, self.doc, 2)["words"][20:24]), "Mine"))
        self.write("sn_pasted", 1, "Pasted reply", source="agent")
        self.assertEqual(self.visit(show="all")["items"], [])
        self.assertEqual(self.answer(pinned["id"])["error"]["code"], "NOT_FOUND")
        self.write("sn_ask", 2, "Videos please", 4, 8)
        given = self.answer("sn_ask", resources=[VIDEO])
        self.client.post(f"/user/notes/{given['id']}/review", json={"action": "edit", "text": "My wording"})
        self.assertEqual([i["note_id"] for i in self.visit(show="all")["items"]], ["sn_ask"], "a copied answer is not a new request")

    def test_deleted_notes_paging_arabic_and_pages_without_text(self):
        for n in range(5):
            self.write(f"sn_{n}", 1 + n % 4, f"Question {n}")
        self.client.delete("/api/notes/sn_4")
        self.assertEqual(self.answer("sn_4")["error"]["code"], "NOT_FOUND")
        first = self.visit(limit=3)
        rest = self.visit(limit=3, cursor=first["next_cursor"])
        self.assertEqual((len(first["items"]), len(rest["items"]), rest["next_cursor"]), (3, 1, None))
        for make, page_note in ((make_scenarios.arabic, "فيديوهات عن هذا القسم"), (make_scenarios.picture_only, "What does this page say?")):
            doc = support.upload(self.client, make(), "x.pdf")
            _, headers = support.grant(self.user, docs=[doc])
            self.write(f"sn_x{len(page_note)}", 1, page_note, doc=doc)
            item = support.tool(self.out, headers, "mnfz_read_notes", {"doc_id": doc})["items"][0]
            self.assertEqual(item["note"], page_note)
            res = support.tool(self.out, headers, "mnfz_answer_note", {
                "request_id": support.request_id(), "doc_id": doc, "note_id": item["note_id"], "text": "إجابة"})
            self.assertTrue(res["ok"], res)


if __name__ == "__main__":
    unittest.main()
