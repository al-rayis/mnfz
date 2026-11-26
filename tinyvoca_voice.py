"""
tiny-voca-arabic: a small Modern Standard Arabic voice that runs on the CPU.

Text goes through numbers-to-words, the CATT diacritizer and MSA phoneme rules
(third_party/), then one ONNX model makes 24 kHz audio. Available when its model
files are in models/ (the Dockerfile downloads them). Arabic only: Latin text is
not spoken, so app.py sends chunks that aren't mainly Arabic to Piper instead.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import wave

_HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(_HERE, "models", "tiny-voca-arabic")
CATT_DIR = os.path.join(_HERE, "models", "catt-ed")
_FILES = (os.path.join(MODEL_DIR, "model.onnx"), os.path.join(MODEL_DIR, "model.json"),
          os.path.join(CATT_DIR, "encoder.onnx"), os.path.join(CATT_DIR, "decoder.onnx"))

VOICE = "tiny-voca-arabic"
LABEL = "tiny-voca · عربي فصيح"
_THREADS = 2
_PHRASE_CACHE_LIMIT = 5000

# Same splitting as the model's demo: sentences, then clauses or halves if one is too long.
_SENTENCE_END = re.compile(r"(?<=[.!?؟…])\s+(?=\S)")
_CLAUSE_END = re.compile(r"(?<=[،,;؛:])\s+")
_GAP_SECONDS = 0.12

_lock = threading.Lock()   # the front end keeps module-level state
_model = None


class NothingToSay(ValueError):
    """The text has no Arabic for this voice to read."""


def is_available() -> bool:
    if not all(os.path.exists(path) for path in _FILES):
        return False
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def list_voices() -> list[dict]:
    return [{"name": VOICE, "engine": "tinyvoca", "label": LABEL}] if is_available() else []


class _Model:
    def __init__(self):
        sys.path.insert(0, os.path.join(_HERE, "third_party"))
        os.environ.setdefault("CATT_THREADS", str(_THREADS))
        import numpy as np
        import onnxruntime as ort
        from catt_tashkeel import CATTEncoderDecoder
        from tiny_voca_ar import arabic_frontend, text
        from tiny_voca_ar.numbers import expand_numbers

        # Hand the front end a diacritizer built from local files, so it never downloads one.
        arabic_frontend._diacritizer = CATTEncoderDecoder(
            encoder_path=os.path.join(CATT_DIR, "encoder.onnx"),
            decoder_path=os.path.join(CATT_DIR, "decoder.onnx"))
        with open(os.path.join(MODEL_DIR, "model.json"), encoding="utf-8") as f:
            meta = json.load(f)
        options = ort.SessionOptions()
        options.intra_op_num_threads = _THREADS
        self.session = ort.InferenceSession(os.path.join(MODEL_DIR, "model.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        self.rate = meta["sample_rate"]
        self.max_tokens = meta["max_tokens"] - 12
        self.np = np
        self.text = text
        self.expand_numbers = expand_numbers

    def _run(self, phones):
        np = self.np
        one = lambda v: np.array([v], dtype=np.float32)
        audio, _ = self.session.run(None, {
            "tokens": np.array([phones.ids], dtype=np.int64),
            "stress": np.array([phones.stress], dtype=np.int64),
            "voice": np.array([0], dtype=np.int64),
            "speed": one(1.0), "pitch_shift": one(0.0), "pitch_range": one(1.0)})
        return audio[0]

    def speak(self, text: str, should_cancel=None):
        text = text.strip()
        if text and text[-1] not in ".!?؟…":
            text += "."
        waves = []
        gap = self.np.zeros(int(_GAP_SECONDS * self.rate), dtype=self.np.float32)

        def read(piece: str) -> None:
            if should_cancel is not None and should_cancel():
                raise RuntimeError("tiny-voca synthesis cancelled")
            try:
                phones = self.text.phonemize(piece)
            except self.text.NothingToPronounce:
                return
            if len(phones) <= self.max_tokens:
                waves.extend([self._run(phones), gap])
                return
            for part in _pieces(piece):
                read(part)

        for sentence in _SENTENCE_END.split(self.expand_numbers(text)):
            if sentence.strip():
                read(sentence)
        # The front end remembers every phrase it diacritized; keep that bounded.
        if len(self.text._cache or ()) > _PHRASE_CACHE_LIMIT:
            self.text._cache.clear()
        if not waves:
            raise NothingToSay("no Arabic text to read")
        audio = self.np.concatenate(waves[:-1])
        peak = float(self.np.abs(audio).max())
        if peak > 0.99:
            audio = audio * (0.99 / peak)
        return audio


def _pieces(text: str) -> list[str]:
    parts = [p for p in _CLAUSE_END.split(text) if p.strip()]
    if len(parts) > 1:
        return parts
    words = text.split()
    if len(words) < 2:
        return []
    half = len(words) // 2
    return [" ".join(words[:half]), " ".join(words[half:])]


def _get_model() -> _Model:
    global _model
    if _model is None:
        _model = _Model()
    return _model


def warm() -> None:
    with _lock:
        _get_model().speak("مرحبا.")


def synthesize(text: str, output_path: str, should_cancel=None) -> None:
    """Render `text` to a 24 kHz 16-bit mono WAV. Raises NothingToSay if it has no Arabic."""
    with _lock:
        model = _get_model()
        audio = model.speak(text, should_cancel)
        rate = model.rate
        samples = (audio * 32767).astype("<i2").tobytes()
    with wave.open(output_path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples)
