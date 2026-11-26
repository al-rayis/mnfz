"""Run from the repo root: python -m unittest discover -s tests"""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_cache = tempfile.TemporaryDirectory()
os.environ["AUDIO_CACHE_DIR"] = _cache.name
os.environ["AZURE_TTS_ENABLED"] = "0"
os.environ["PREWARM_PARAGRAPHS"] = "0"

import fitz  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app as server  # noqa: E402
import synth_pipeline as pipeline  # noqa: E402


async def fake_run(key, _payload, _priority):
    with open(server.cached_path(key), "wb") as f:
        f.write(b"RIFF")
    with open(pipeline.window_path(server.cached_path(key)), "w") as f:
        json.dump({"start": 0, "end": 1}, f)


def chunk_lines(response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


class SynthesisApi(unittest.TestCase):
    def setUp(self):
        for name in os.listdir(_cache.name):
            os.remove(os.path.join(_cache.name, name))
        self.client = TestClient(server.app)
        patches = [
            mock.patch.object(server._scheduler, "run", fake_run),
            mock.patch.object(server, "_synth_limit", pipeline.RateLimiter(100)),
            mock.patch.object(server, "_voice_is_known", lambda *_: True),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def post(self, text="hello", engine="piper", **headers):
        return self.client.post("/synthesize", json={"text": text, "voice": "v", "engine": engine}, headers=headers)

    def test_unknown_engine(self):
        response = self.post(engine="nope")
        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.json())

    def test_text_too_long(self):
        self.assertEqual(self.post("x" * (server.SYNTH_MAX_CHARS + 1)).status_code, 422)

    def test_empty_text(self):
        self.assertEqual(self.post("   ").status_code, 400)

    def test_azure_stays_gated(self):
        self.assertEqual(self.post(engine="azure").status_code, 403)

    def test_over_budget_gets_429_and_retry_after(self):
        self.assertEqual(self.post("a" * 100).status_code, 200)
        response = self.post("b" * 50)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "30")
        self.assertIn("error", response.json())

    def test_cached_audio_is_free(self):
        self.assertEqual(self.post("a" * 100).status_code, 200)
        self.assertEqual(self.post("a" * 100).status_code, 200)

    def test_budget_follows_last_forwarded_address(self):
        self.assertEqual(self.post("a" * 100, **{"X-Forwarded-For": "9.9.9.9, 1.1.1.1"}).status_code, 200)
        spoofed = self.post("b" * 50, **{"X-Forwarded-For": "8.8.8.8, 1.1.1.1"})
        self.assertEqual(spoofed.status_code, 429)
        other = self.post("c" * 50, **{"X-Forwarded-For": "9.9.9.9, 2.2.2.2"})
        self.assertEqual(other.status_code, 200)

    def test_chunks_report_429_per_line(self):
        response = self.client.post("/synthesize/chunks", json={"chunks": [
            {"id": "one", "text": "a" * 100, "voice": "v", "engine": "piper"},
            {"id": "two", "text": "b" * 50, "voice": "v", "engine": "piper"},
        ]})
        self.assertEqual(response.status_code, 200)
        lines = {line["id"]: line for line in chunk_lines(response) if "id" in line}
        self.assertEqual(lines["one"]["status"], "ok")
        self.assertEqual(lines["two"]["code"], 429)
        self.assertEqual(lines["two"]["retry_after"], 30)


class ExtractApi(unittest.TestCase):
    def upload(self, client):
        document = fitz.open()
        document.new_page().insert_text((40, 40), "hello world")
        return client.post("/extract", files={"file": ("a.pdf", document.tobytes(), "application/pdf")})

    def test_returns_pages_and_binds_the_session_once(self):
        client = TestClient(server.app)
        first = self.upload(client)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["total_pages"], 1)
        self.assertEqual([w["text"] for w in first.json()["pages"][0]["words"]], ["hello", "world"])
        self.assertIn(server._SID_COOKIE, first.headers["set-cookie"])
        self.assertNotIn("set-cookie", self.upload(client).headers)

    def test_only_the_uploader_can_render_page_images(self):
        owner = TestClient(server.app)
        doc_id = self.upload(owner).json()["doc_id"]
        self.assertEqual(owner.get(f"/page-image/{doc_id}/1").status_code, 200)
        self.assertEqual(owner.get(f"/page-image/{doc_id}/2").status_code, 404)
        self.assertEqual(TestClient(server.app).get(f"/page-image/{doc_id}/1").status_code, 404)


if __name__ == "__main__":
    unittest.main()
