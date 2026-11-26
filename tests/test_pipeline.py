"""Run from the repo root: python -m unittest discover -s tests"""
import json
import pathlib
import random
import shutil
import subprocess
import sys
import unicodedata
import unittest

import numpy as np
from pydub import AudioSegment, effects

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import synth_pipeline as pipeline  # noqa: E402


def segment(samples: np.ndarray, rate: int = 22050) -> AudioSegment:
    return AudioSegment(data=samples.astype("<i2").tobytes(), sample_width=2, frame_rate=rate, channels=1)


class CompressorMatchesPydub(unittest.TestCase):
    def check(self, seg: AudioSegment) -> None:
        ours = np.frombuffer(pipeline.compress_dynamic_range(seg)._data, dtype="<i2").astype(int)
        theirs = np.frombuffer(effects.compress_dynamic_range(seg)._data, dtype="<i2").astype(int)
        self.assertEqual(len(ours), len(theirs))
        if len(ours):
            self.assertLessEqual(int(np.abs(ours - theirs).max()), 1)

    def test_speech_like_bursts(self):
        rng = np.random.default_rng(7)
        t = np.arange(22050) / 22050
        envelope = 0.5 + 0.5 * np.sin(2 * np.pi * 3 * t)
        self.check(segment(envelope * (22000 * np.sin(2 * np.pi * 220 * t) + rng.normal(0, 2500, t.size))))

    def test_full_scale(self):
        self.check(segment(np.resize([32767, -32768], 4000)))

    def test_silence(self):
        self.check(segment(np.zeros(3000)))

    def test_shorter_than_attack_window(self):
        self.check(segment(np.array([12000, -9000, 15000])))

    def test_empty(self):
        self.check(segment(np.array([], dtype=np.int16)))

    def test_other_formats_use_pydub(self):
        seg = AudioSegment(data=bytes(4000), sample_width=2, frame_rate=22050, channels=2)
        self.assertEqual(pipeline.compress_dynamic_range(seg)._data, effects.compress_dynamic_range(seg)._data)


class RateLimiterBehaviour(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.limit = pipeline.RateLimiter(600, clock=lambda: self.now)

    def test_allows_up_to_capacity_then_reports_wait(self):
        self.assertEqual(self.limit.take("a", 600), 0)
        self.assertAlmostEqual(self.limit.take("a", 100), 10)

    def test_refills_over_time(self):
        self.limit.take("a", 600)
        self.now = 10
        self.assertEqual(self.limit.take("a", 100), 0)

    def test_rejected_request_spends_nothing(self):
        self.limit.take("a", 550)
        self.assertGreater(self.limit.take("a", 100), 0)
        self.assertEqual(self.limit.take("a", 50), 0)

    def test_clients_are_independent(self):
        self.limit.take("a", 600)
        self.assertEqual(self.limit.take("b", 600), 0)

    def test_request_larger_than_capacity_can_still_pass(self):
        self.assertEqual(self.limit.take("a", 5000), 0)

    def test_zero_disables(self):
        self.assertEqual(pipeline.RateLimiter(0).take("a", 10 ** 9), 0)

    def test_idle_clients_are_forgotten(self):
        self.limit._MAX_CLIENTS = 2
        self.limit.take("a", 1)
        self.limit.take("b", 1)
        self.now = 120
        self.limit.take("c", 1)
        self.assertEqual(set(self.limit._buckets), {"c"})


def between(text: str, start: str, end: str) -> str:
    first = text.index(start)
    return text[first:text.index(end, first)]


JS_DRIVER = """
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = input.map(words => {
    const speak = words.filter(w => !w.skip).map(w => w.text);
    const chunks = [];
    for (const para of buildParagraphs(words)) {
        const slice = speak.slice(para.startSpeakIdx, para.endSpeakIdx + 1);
        for (const piece of splitParagraphWords(slice, para.startSpeakIdx)) chunks.push(piece.text);
    }
    return chunks;
});
console.log(JSON.stringify(out));
"""


def random_page(rng: random.Random) -> list[dict]:
    stems = ["الكتاب", "المعرفة", "في", "من", "مدرسة", "بِسْمِ", "reading", "Dr.", "a.m.", "e.g.", "U.S.", "3.", "42",
             "١٢٣", "test", "😀", "طويلة" * 30, "x" * 600, "(نص)", "«قول»", "…", "—", "%", "٪"]
    tails = ["", "", "", "", ".", "،", ",", "؟", "!", ":", "؛", '."', ".»", ".)", "?”"]
    words: list[dict] = []
    block = 0
    for _ in range(rng.randint(1, 500)):
        if rng.random() < 0.04:
            block += 1
        text = unicodedata.normalize("NFC", rng.choice(stems) + rng.choice(tails))
        words.append({"text": text, "block": block, "skip": rng.random() < 0.05})
    return words


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ChunkerParity(unittest.TestCase):
    """Prewarmed audio is only found if the client asks for byte-identical text."""

    def test_python_and_javascript_agree(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        source = (between(html, "function joinWordTexts", "function bsearch")
                  + between(html, "const CHUNK_MIN", "function chunksForPage")
                  + JS_DRIVER)
        rng = random.Random(20261109)
        pages = [random_page(rng) for _ in range(300)]
        done = subprocess.run(["node", "-e", source], input=json.dumps(pages), capture_output=True,
                              text=True, encoding="utf-8", check=True)
        js_chunks = json.loads(done.stdout)
        for words, expected in zip(pages, js_chunks):
            ours = [c for para in pipeline.page_paragraphs(words) for c in pipeline.split_paragraph(para)]
            self.assertEqual(ours, expected)


if __name__ == "__main__":
    unittest.main()
