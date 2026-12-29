"""Shared books: who gets in, what they may see, and what an assistant can reach."""
import os
import unittest
import uuid
from unittest import mock

import app as server
import auth
import identity
import together
from errors import ApiError
from fastapi.testclient import TestClient
from tests import support
from tests.make_pdfs import build


@mock.patch.dict(os.environ, {"MNFZ_FEATURE_TOGETHER": "1"})
class Together(unittest.TestCase):
    def setUp(self):
        self.pdf = build(4)
        self.ana, self.ana_user = self.person("ana")
        self.doc = support.upload(self.ana, self.pdf, "Calm reading.pdf")

    def person(self, name):
        client = TestClient(server.app)
        return client, support.sign_in(client, f"together-{self._testMethodName}-{name}")

    def share(self, **body):
        res = self.ana.post("/api/together", json={"doc_id": self.doc, **body})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["id"]

    def bring(self, book, name, role="write"):
        client, user = self.person(name)
        token = self.ana.post(f"/api/together/{book}/invite", json={"role": role}).json()["token"]
        self.assertEqual(client.post("/api/together/join", json={"token": token}).status_code, 200)
        return client, user

    def assistant(self, user, book, label="Helper"):
        grant = identity.create_grant(user["id"], scopes=support.SUGGEST, docs=[self.doc], together=[book],
                                      audience=support.PUBLIC + "/api/agent", label=label)
        head = {"Authorization": "Bearer " + identity.issue_tokens(grant)["access_token"]}
        return grant, lambda tool, **args: support.external().post(f"/api/agent/tools/{tool}", headers=head, json=args)

    def note(self, client, book, **body):
        return client.post(f"/api/together/{book}/notes", json={"page": 1, "start": 4, "end": 8, "text": "Why calm?", **body})

    def code(self, res):
        return res.json()["error"]["code"]

    def test_two_people_and_an_assistant_see_each_other(self):
        book = self.share(mode="pages", first=1, last=2, may_share=True)
        ben, ben_user = self.bring(book, "ben")
        first = self.note(self.ana, book).json()["note"]
        self.assertTrue(first["quote"])
        seen = ben.get(f"/api/together/{book}/live?after=0&page=2").json()
        self.assertEqual([n["text"] for n in seen["notes"]], ["Why calm?"])
        self.assertFalse(seen["notes"][0]["mine"])
        _, tool = self.assistant(ben_user, book)
        self.assertEqual(tool("mnfz_together_list").json()["books"][0]["book_id"], book)
        read = tool("mnfz_together_read", book_id=book, page=1).json()
        self.assertEqual(read["notes"][0]["id"], first["id"])
        self.assertIn("Chapter 1 page 1", read["page"]["text"])
        ask = dict(book_id=book, reply_to=first["id"], text="Because the page comes first.", request_id=str(uuid.uuid4()))
        self.assertEqual(tool("mnfz_together_note", **ask).status_code, 200)
        self.assertEqual(tool("mnfz_together_note", **ask).status_code, 200)            # a retry adds nothing
        news = self.ana.get(f"/api/together/{book}/live?after={seen['cursor']}").json()
        self.assertEqual([(n["by"]["kind"], n["by"]["with"]) for n in news["notes"]], [("assistant", "Together-Test_Two_People_And_An_Assistant_See_Each_Other-Ben"[:60])])
        here = {p["name"][-6:]: p["here"] for p in news["people"]}
        self.assertEqual(here["Helper"], 1)
        self.assertEqual([p["here"] for p in news["people"] if p["kind"] == "person"][1], 2)

    def test_strangers_and_removed_people_get_nothing(self):
        book = self.share(mode="pages", may_share=True)
        eve, _ = self.person("eve")
        ben, ben_user = self.bring(book, "ben")
        _, tool = self.assistant(ben_user, book)
        paths = ("", "/live", "/page/1", "/page/1/image")
        for path in paths:
            self.assertEqual(eve.get(f"/api/together/{book}{path}").status_code, 404, path)
            self.assertEqual(ben.get(f"/api/together/{book}{path}").status_code, 200, path)
            self.assertEqual(TestClient(server.app).get(f"/api/together/{book}{path}").status_code, 401, path)
        self.assertEqual(self.note(eve, book).status_code, 404)
        who = next(p["id"] for p in self.ana.get(f"/api/together/{book}").json()["people"] if p.get("role") == "write")
        self.assertEqual(eve.delete(f"/api/together/{book}/people/{who}").status_code, 404)
        self.assertEqual(self.ana.delete(f"/api/together/{book}/people/{who}").status_code, 200)
        for path in paths:
            self.assertEqual(ben.get(f"/api/together/{book}{path}").status_code, 404, path)
        self.assertEqual(tool("mnfz_together_read", book_id=book).status_code, 404)       # their assistant goes too
        token = self.ana.post(f"/api/together/{book}/invite", json={}).json()["token"]
        self.assertEqual(ben.post("/api/together/join", json={"token": token}).status_code, 404)

    def test_link_gives_only_its_role_and_can_be_turned_off(self):
        book = self.share(mode="pages", may_share=True)
        old = self.ana.post(f"/api/together/{book}/invite", json={"role": "read"}).json()["token"]
        ben, _ = self.person("ben")
        self.assertEqual(ben.post("/api/together/join", json={"token": old}).status_code, 200)
        self.assertEqual(self.code(self.note(ben, book)), "SCOPE_REQUIRED")
        self.assertEqual(ben.post(f"/api/together/{book}/invite", json={}).status_code, 403)
        new = self.ana.post(f"/api/together/{book}/invite", json={"role": "write"}).json()["token"]
        cat, _ = self.person("cat")
        self.assertEqual(cat.post("/api/together/join", json={"token": old}).status_code, 404)
        self.assertEqual(ben.post("/api/together/join", json={"token": new}).status_code, 200)
        self.assertEqual(self.code(self.note(ben, book)), "SCOPE_REQUIRED")               # a link never raises a role
        self.ana.delete(f"/api/together/{book}/invite")
        for token in (new, ""):
            self.assertEqual(cat.post("/api/together/join", json={"token": token}).status_code, 404)

    def test_nobody_learns_an_email_or_account_number(self):
        book = self.share(mode="pages", may_share=True)
        ben, _ = self.bring(book, "ben")
        self.note(self.ana, book)
        for path in ("", "/live"):
            body = ben.get(f"/api/together/{book}{path}").text
            self.assertNotIn("@", body)
            self.assertNotIn("user_id", body)
            self.assertNotIn(self.doc, body)

    def test_own_copy_mode_shows_pages_only_to_those_who_have_the_book(self):
        book = self.share()
        ben, _ = self.bring(book, "ben")
        self.note(self.ana, book)
        self.assertEqual(self.code(ben.get(f"/api/together/{book}/page/1")), "BOOK_UNAVAILABLE")
        self.assertEqual(self.code(ben.get(f"/api/together/{book}/page/1/image")), "BOOK_UNAVAILABLE")
        self.assertEqual(self.code(self.note(ben, book)), "BOOK_UNAVAILABLE")
        self.assertEqual(self.note(ben, book, start=None, end=None).status_code, 200)     # no words needed: allowed
        self.assertEqual(len(ben.get(f"/api/together/{book}/live").json()["notes"]), 2)
        support.upload(ben, self.pdf)
        self.assertEqual(ben.get(f"/api/together/{book}/page/1").status_code, 200)

    def test_only_the_chosen_pages_are_shared(self):
        self.assertEqual(self.ana.post("/api/together", json={"doc_id": self.doc, "mode": "pages"}).status_code, 422)
        self.assertEqual(self.ana.post("/api/together", json={"doc_id": "0" * 64}).status_code, 404)
        book = self.share(mode="pages", first=2, last=3, may_share=True)
        ben, ben_user = self.bring(book, "ben")
        _, tool = self.assistant(ben_user, book)
        for page, status in ((1, 400), (2, 200), (3, 200), (4, 400)):
            self.assertEqual(ben.get(f"/api/together/{book}/page/{page}").status_code, status)
            self.assertEqual(ben.get(f"/api/together/{book}/page/{page}/image").status_code, status)
            self.assertEqual(tool("mnfz_together_read", book_id=book, page=page).status_code, status)
        self.assertEqual(self.note(ben, book, page=1).status_code, 400)

    def test_a_note_cannot_carry_a_long_copy_or_an_invented_quote(self):
        book = self.share(mode="pages", may_share=True)
        self.assertEqual(self.note(self.ana, book, start=0, end=40).status_code, 422)
        self.assertNotIn("invented", self.note(self.ana, book, quote="invented").json()["note"]["quote"])
        _, tool = self.assistant(self.ana_user, book)
        self.assertEqual(self.code(tool("mnfz_together_note", book_id=book, page=1, quote="words that are not there",
                                        text="x", request_id=str(uuid.uuid4()))), "QUOTE_NOT_FOUND")

    def test_a_shared_book_assistant_reaches_nothing_else(self):
        """Even when asked for library access in the same approval."""
        book = self.share(mode="pages", may_share=True)
        other = self.share(mode="pages", may_share=True)
        grant, tool = self.assistant(self.ana_user, book)
        for name, args in (("mnfz_read_pdf_pages", {"doc_id": self.doc, "start_page": 1}), ("mnfz_list_workspaces", {}),
                           ("mnfz_read_notes", {"doc_id": self.doc}), ("mnfz_kg_query", {})):
            self.assertEqual(self.code(tool(name, **args)), "SCOPE_REQUIRED", name)
        self.assertEqual(tool("mnfz_together_read", book_id=other).status_code, 404)
        found = next(g for g in identity.list_grants(f"u:{self.ana_user['id']}") if g["id"] == grant)
        self.assertEqual((found["scopes"], found["books"]), ([identity.TOGETHER_SCOPE], ["Calm reading.pdf"]))
        _, head = support.grant(self.ana_user, docs=[self.doc], audience="/api/agent")    # and the other way round
        res = support.external().post("/api/agent/tools/mnfz_together_read", headers=head, json={"book_id": book})
        self.assertEqual(self.code(res), "SCOPE_REQUIRED")
        eve = self.person("eve")[1]
        with self.assertRaises(ApiError):
            identity.create_grant(eve["id"], scopes=[], together=[book], audience="x", label="Eve")

    def test_approval_page_keeps_library_and_shared_book_apart(self):
        book = self.share(mode="pages", may_share=True)
        code = support.external().post("/api/agent/pair/start", json={"agent_name": "Mixer", "scopes": support.SUGGEST}).json()
        page = self.ana.get("/pair/" + code["user_code"]).text
        self.assertIn(f'name="together" value="{book}"', page)
        field = lambda name: page.split(f'name="{name}" value="')[1].split('"')[0]
        self.ana.post("/approve", data={"only": "together", "request": field("request"), "csrf": field("csrf"), "together": book,
                                        "doc": self.doc, "scope": "books:read", "decision": "allow"})
        found = next(g for g in identity.list_grants(f"u:{self.ana_user['id']}") if g["label"] == "Mixer")
        self.assertEqual(found["scopes"], [identity.TOGETHER_SCOPE])

    def test_assistants_stop_until_a_person_speaks(self):
        book = self.share(mode="pages", may_share=True)
        first = self.note(self.ana, book).json()["note"]["id"]
        one, two = self.assistant(self.ana_user, book, "One")[1], self.assistant(self.ana_user, book, "Two")[1]
        say = lambda tool, n: tool("mnfz_together_note", book_id=book, reply_to=first, text=f"Point {n}",
                                   request_id=str(uuid.uuid4()))
        for n in range(together.MAX_ASSISTANT_RUN):
            self.assertEqual(say((one, two)[n % 2], n).status_code, 200)
        self.assertEqual(self.code(say(one, 9)), "DENSITY_LIMIT")
        self.note(self.ana, book, reply_to=first, text="Go on")
        self.assertEqual(say(one, 10).status_code, 200)

    def test_removing_notes_and_closing(self):
        book = self.share(mode="pages", may_share=True)
        ben, _ = self.bring(book, "ben")
        mine, his = self.note(self.ana, book).json()["note"]["id"], self.note(ben, book).json()["note"]["id"]
        self.note(ben, book, reply_to=mine)
        self.assertEqual(ben.delete(f"/api/together/{book}/notes/{mine}").status_code, 404)
        cursor = ben.get(f"/api/together/{book}/live").json()["cursor"]
        self.assertEqual(self.ana.delete(f"/api/together/{book}/notes/{mine}").status_code, 200)
        gone = ben.get(f"/api/together/{book}/live?after={cursor}").json()["notes"]
        self.assertEqual([n["deleted"] for n in gone], [True, True])                      # the note and its reply
        self.assertEqual(self.ana.delete(f"/api/together/{book}/notes/{his}").status_code, 200)
        self.assertEqual(ben.delete(f"/api/together/{book}").status_code, 403)
        self.assertEqual(self.ana.delete(f"/api/together/{book}").status_code, 200)
        self.assertEqual(ben.get(f"/api/together/{book}").status_code, 404)
        conn = auth.get_db()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM together_notes WHERE book_id=?", (book,)).fetchone()[0], 0)
        conn.close()
        self.assertEqual(self.ana.get("/api/together").json()["library"][0]["doc_id"], self.doc)

    def test_off_means_gone(self):
        book = self.share(mode="pages", may_share=True)
        _, tool = self.assistant(self.ana_user, book)
        with mock.patch.dict(os.environ, {"MNFZ_FEATURE_TOGETHER": "0"}):
            for path in ("/together", "/api/together", f"/api/together/{book}"):
                self.assertEqual(self.ana.get(path).status_code, 404, path)
            self.assertEqual(tool("mnfz_together_read", book_id=book).status_code, 404)


if __name__ == "__main__":
    unittest.main()
