"""Acknowledged writes survive losing the container. The volume commit is simulated by copying the files."""
import pathlib
import shutil
import sqlite3
import tempfile
import unittest
import uuid

from fastapi.testclient import TestClient

import app as server
import auth
import durability
from tests import support
from tests.make_pdfs import build


class Durability(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        self.user = support.sign_in(self.client, f"durable-{self._testMethodName}")
        self.doc = support.upload(self.client, build(2))
        self.volume = pathlib.Path(tempfile.mkdtemp())     # what would remain after a crash
        self.commits, self.broken = 0, False
        durability.install(self.commit, auth.DB_PATH)
        self.addCleanup(durability.install, None, "")

    def commit(self):
        if self.broken:
            raise OSError("volume unavailable")
        self.commits += 1
        for suffix in ("", "-wal"):
            if pathlib.Path(auth.DB_PATH + suffix).exists():
                shutil.copy(auth.DB_PATH + suffix, self.volume / f"db{suffix}")

    def surviving(self, note_id):
        conn = sqlite3.connect(self.volume / "db")
        try:
            return conn.execute("SELECT COUNT(*) FROM anchored_notes WHERE id=?", (note_id,)).fetchone()[0]
        finally:
            conn.close()

    def save(self, note_id):
        return self.client.post("/api/notes/sync", json={"doc_id": self.doc, "notes": [
            {"id": note_id, "doc_id": self.doc, "page": 1, "text": "kept"}]})

    def test_acknowledged_note_is_already_on_the_volume(self):
        note_id = "sn_" + uuid.uuid4().hex
        self.assertEqual(self.save(note_id).status_code, 200)
        self.assertEqual(self.surviving(note_id), 1)

    def test_failed_commit_is_not_acknowledged_and_retry_saves_once(self):
        note_id = "sn_" + uuid.uuid4().hex
        self.broken = True
        response = self.save(note_id)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (503, "SAVE_PENDING"))
        self.broken = False
        again = self.save(note_id)
        self.assertEqual(again.status_code, 200)
        self.assertEqual([n["id"] for n in again.json()["notes"]].count(note_id), 1)
        self.assertEqual(self.surviving(note_id), 1)

    def test_reading_and_empty_syncs_commit_nothing(self):
        self.client.post("/api/notes/sync", json={"doc_id": self.doc, "notes": []})
        before = self.commits
        for _ in range(3):
            self.client.post("/api/notes/sync", json={"doc_id": self.doc, "notes": []})
            self.client.get(f"/api/notes?doc_id={self.doc}")
        _, headers = support.grant(self.user, docs=[self.doc], scopes=("books:read",), label="R", audience="/api/agent")
        read = lambda: self.client.post("/api/agent/tools/mnfz_read_pdf_pages", headers=headers,
                                        json={"doc_id": self.doc, "start_page": 1, "end_page": 1})
        self.assertEqual(read().status_code, 200)
        before = self.commits
        for _ in range(3):
            self.assertEqual(read().status_code, 200)
        self.assertEqual(self.commits, before)

    def test_upload_reports_unsaved_when_the_commit_fails(self):
        self.broken = True
        response = self.client.post("/extract", files={"file": ("c.pdf", build(3), "application/pdf")})
        self.assertEqual((response.status_code, response.headers["x-mnfz-saved"]), (200, "failed"))


if __name__ == "__main__":
    unittest.main()
