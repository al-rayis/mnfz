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
            # Own cache dir and no prewarm, whichever test module imported app first.
            mock.patch.object(server, "CACHE_DIR", _cache.name),
            mock.patch.object(server, "PREWARM_PARAGRAPHS", 0),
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

    def test_password_protected_pdf_requires_password_and_unlocks(self):
        client = TestClient(server.app)
        doc = fitz.open()
        doc.new_page().insert_text((40, 40), "secret text")
        raw = doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="pass123", owner_pw="owner123")
        doc.close()
        locked = client.post("/extract", files={"file": ("locked.pdf", raw, "application/pdf")})
        self.assertEqual(locked.status_code, 422)
        self.assertEqual(locked.json()["code"], "password_required")
        unlocked = client.post(
            "/extract",
            files={"file": ("locked.pdf", raw, "application/pdf")},
            data={"password": "pass123"},
        )
        self.assertEqual(unlocked.status_code, 200)
        self.assertEqual(unlocked.json()["word_count"], 2)

    def test_oversized_pdf_returns_413(self):
        client = TestClient(server.app)
        with mock.patch.object(server, "MAX_PDF_BYTES", 32):
            resp = client.post("/extract", files={"file": ("big.pdf", b"%PDF-1.4 " + b"0" * 64, "application/pdf")})
        self.assertEqual(resp.status_code, 413)
        self.assertEqual(resp.json()["code"], "file_too_large")

    def test_sample_pdfs_served(self):
        client = TestClient(server.app)
        for lang in ("en", "ar"):
            resp = client.get(f"/samples/{lang}")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers["content-type"], "application/pdf")
            self.assertTrue(resp.content.startswith(b"%PDF-"))

    def test_cloud_voice_clone_isolated_from_anonymous_visitors(self):
        client = TestClient(server.app)
        state = client.get("/voice-clone/state").json()
        self.assertEqual(state["profiles"], [])
        self.assertIsNone(state["active_profile_id"])
        voices = client.get("/voices").json()["voices"]
        self.assertFalse(any(v.get("placeholder") for v in voices))
        self.assertFalse(any(v["engine"] == "voice_clone" and v.get("cloned") for v in voices))


def _char(c, x0, x1, y0=105.7, y1=131.56):
    return {"c": c, "bbox": (x0, y0, x1, y1)}


class _FakePage:
    def __init__(self, chars):
        self._chars = chars

    def get_text(self, kind, textpage=None):
        assert kind == "rawdict"
        return {"blocks": [{"number": 0, "lines": [{"spans": [{"chars": self._chars}]}]}]}


class ReversedLamAlef(unittest.TestCase):
    # Character boxes as PyMuPDF reports them for "األساس" in a real journal PDF.
    GARBLED = [_char("ا", 397.39, 400.76), _char("أ", 397.39, 397.39), _char("ل", 390.81, 397.39),
               _char("س", 380.71, 390.81), _char("ا", 378.09, 380.71), _char("س", 370.0, 378.09)]

    def word(self, chars):
        text = "".join(c["c"] for c in chars)
        return (min(c["bbox"][0] for c in chars), 105.7, max(c["bbox"][2] for c in chars), 131.56, text, 0, 0, 0)

    def fix(self, chars):
        return server._fix_reversed_lam_alef(_FakePage(chars), None, [self.word(chars)])[0][4]

    def test_swaps_the_zero_width_alef_back_behind_the_lam(self):
        self.assertEqual(self.fix(self.GARBLED), "الأساس")

    def test_plain_alef_lam_is_left_alone(self):
        # A real definite article: the alef has its own width.
        chars = [_char("ا", 397.39, 400.76), _char("ل", 390.81, 397.39), _char("ك", 380.0, 390.81)]
        self.assertEqual(self.fix(chars), "الك")

    def test_word_whose_characters_dont_line_up_is_left_alone(self):
        word = (*self.word(self.GARBLED)[:4], "األساسي", 0, 0, 0)
        result = server._fix_reversed_lam_alef(_FakePage(self.GARBLED), None, [word])
        self.assertEqual(result[0][4], "األساسي")

    def test_page_words_uses_the_fix(self):
        with mock.patch.object(server, "_fix_reversed_lam_alef", side_effect=lambda p, t, w: w) as fix:
            document = fitz.open()
            document.new_page().insert_text((40, 40), "x")
            server._page_words(document, 0)
        fix.assert_called_once()

    def test_extract_keeps_correct_pdfs_unchanged(self):
        document = fitz.open()
        document.new_page().insert_text((40, 40), "alpha beta")
        words, _, _ = server._page_words(document, 0)
        self.assertEqual([w[4] for w in words], ["alpha", "beta"])


class TinyVocaEngine(unittest.TestCase):
    def test_unknown_voice_is_rejected(self):
        with self.assertRaises(server._Rejected) as caught:
            server._check_request("مرحبا", "someone-else", "tinyvoca")
        self.assertEqual(caught.exception.status, 422)

    def test_missing_model_gives_503(self):
        with mock.patch.object(server.tinyvoca_voice, "is_available", return_value=False):
            with self.assertRaises(server._Rejected) as caught:
                server._check_request("مرحبا بكم", server.tinyvoca_voice.DEFAULT_VOICE, "tinyvoca")
        self.assertEqual(caught.exception.status, 503)

    def test_arabic_goes_to_tinyvoca(self):
        with mock.patch.object(server.tinyvoca_voice, "synthesize") as tiny, \
             mock.patch.object(server, "piper_synth") as piper:
            server._tinyvoca_synth("مرحبا بكم في منفذ", "tiny-voca-nm2", "out.wav", server.threading.Event())
        self.assertEqual(tiny.call_args.args[1], "tiny-voca-nm2")
        piper.assert_not_called()

    def test_english_falls_back_to_the_english_piper_voice(self):
        with mock.patch.object(server.tinyvoca_voice, "synthesize") as tiny, \
             mock.patch.object(server, "piper_synth") as piper, \
             mock.patch.object(server, "_piper_voice_names", return_value=["ar_JO-kareem-medium", "en_US-lessac-medium"]):
            server._tinyvoca_synth("Hello and welcome to Mnfz", "tiny-voca-a000", "out.wav", server.threading.Event())
        tiny.assert_not_called()
        self.assertEqual(piper.call_args.args[1], "en_US-lessac-medium")

    def test_nothing_to_say_falls_back_to_piper(self):
        with mock.patch.object(server.tinyvoca_voice, "synthesize", side_effect=server.tinyvoca_voice.NothingToSay()), \
             mock.patch.object(server, "piper_synth") as piper, \
             mock.patch.object(server, "_piper_voice_names", return_value=["ar_JO-kareem-medium"]):
            server._tinyvoca_synth("ـــ مرحبا", "tiny-voca-a000", "out.wav", server.threading.Event())
        self.assertEqual(piper.call_args.args[1], "ar_JO-kareem-medium")

    @unittest.skipUnless(server.tinyvoca_voice.is_available(), "tiny-voca model files not in models/")
    def test_eight_voices_listed_and_they_sound_different(self):
        voices = [v for v in TestClient(server.app).get("/voices").json()["voices"] if v["engine"] == "tinyvoca"]
        names = [v["name"] for v in voices]
        self.assertEqual(names, ["tiny-voca-" + v for v in ("a000", "am6", "nf2", "nm2", "sf1", "sm3", "pf4", "pm2")])
        self.assertTrue(all(v["label"] for v in voices))
        import wave
        audio = {}
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("tiny-voca-a000", "tiny-voca-nm2"):
                path = os.path.join(tmp, name + ".wav")
                server.tinyvoca_voice.synthesize("مرحبا بكم في منفذ.", name, path)
                with wave.open(path) as w:
                    self.assertEqual(w.getframerate(), 24000)
                    self.assertGreater(w.getnframes() / 24000, 0.5)
                    audio[name] = w.readframes(w.getnframes())
        self.assertNotEqual(audio["tiny-voca-a000"], audio["tiny-voca-nm2"])

    def test_unknown_or_old_voice_name_is_rejected(self):
        for name in ("tiny-voca-arabic", "tiny-voca-zz9"):
            with self.assertRaises(server._Rejected):
                server._check_request("مرحبا", name, "tinyvoca")


if __name__ == "__main__":
    unittest.main()
