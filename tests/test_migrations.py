"""Additive, repeatable migrations with a backup that restores."""
import os
import sqlite3
import tempfile
import unittest

import auth
import migrations

LEGACY_NOTE = ("INSERT INTO anchored_notes (id, owner_key, doc_id, page_num, start_idx, end_idx, quote, text) "
               "VALUES ('sn_old', 'u:1', 'abc', 6, 3, 9, 'old quote', 'old text')")


class Migrations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "legacy.db")
        self.old = auth.DB_PATH
        auth.DB_PATH = self.path
        original = migrations.migrate
        migrations.migrate = lambda path: []          # build the pre-redesign schema only
        try:
            auth.init_db()
        finally:
            migrations.migrate = original
        conn = sqlite3.connect(self.path)
        conn.execute(LEGACY_NOTE)
        conn.commit()
        conn.close()

    def tearDown(self):
        auth.DB_PATH = self.old
        self.tmp.cleanup()

    def columns(self, path):
        conn = sqlite3.connect(path)
        try:
            return {r[1] for r in conn.execute("PRAGMA table_info(anchored_notes)")}
        finally:
            conn.close()

    def test_applies_once_keeps_rows_and_restores_from_backup(self):
        self.assertNotIn("anchor_state", self.columns(self.path))
        self.assertEqual(migrations.migrate(self.path), [1, 2, 3, 4, 5, 6])
        self.assertEqual(migrations.migrate(self.path), [])
        conn = sqlite3.connect(self.path)
        row = conn.execute("SELECT page_num, start_idx, end_idx, quote, text, anchor_state, actor_kind, rev "
                           "FROM anchored_notes WHERE id='sn_old'").fetchone()
        conn.close()
        self.assertEqual(row, (6, 3, 9, "old quote", "old text", "legacy", "legacy", 1))
        backup = self.path + ".pre-v1.bak"
        self.assertTrue(os.path.isfile(backup))
        self.assertEqual(os.stat(backup).st_mode & 0o777, 0o600)
        self.assertNotIn("anchor_state", self.columns(backup))
        migrations.restore(self.path, backup)
        self.assertNotIn("anchor_state", self.columns(self.path))
        self.assertEqual(migrations.migrate(self.path), [1, 2, 3, 4, 5, 6])

    def test_failed_step_rolls_back(self):
        def boom(conn):
            conn.execute("CREATE TABLE half_done (x)")
            raise RuntimeError("boom")
        steps = migrations.STEPS
        migrations.STEPS = ((1, boom),)
        try:
            with self.assertRaises(RuntimeError):
                migrations.migrate(self.path)
        finally:
            migrations.STEPS = steps
        conn = sqlite3.connect(self.path)
        self.assertIsNone(conn.execute("SELECT 1 FROM sqlite_master WHERE name='half_done'").fetchone())
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0], 0)
        conn.close()


if __name__ == "__main__":
    unittest.main()
