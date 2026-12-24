#!/usr/bin/env python3
"""
Persistent local Qwen3-TTS worker for Mnfz (MLX on Mac, ONNX on Windows).
Runs inside ~/.local/share/rayis-voice/venv (Python 3.12 + Apple MLX) completely offline.
Communicates over JSON lines on a dedicated protocol pipe so library stdout logs never corrupt JSON.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

# Keep a clean fd for JSON responses; redirect normal stdout (library prints) to stderr
_PROTO_FD = os.dup(sys.stdout.fileno())
os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
_PROTO_OUT = os.fdopen(_PROTO_FD, "w", encoding="utf-8", buffering=1)

import numpy as np

WINDOWS = sys.platform == "win32"
if WINDOWS:
    from run_clone_onnx import Qwen3TtsOnnxCloneEngine
else:
    import mlx.core as mx
    from mlx_audio.tts.utils import load as load_tts_model
    from mlx_audio.tts.models.qwen3_tts.qwen3_tts import load_audio

VOICE_ROOT = Path.home() / ".local/share/rayis-voice"
MODEL_DIR = Path(os.environ.get("QWEN_TTS_MODEL_DIR", str(VOICE_ROOT / "qwen")))


def detect_lang(text: str) -> str:
    arabic = latin = 0
    for ch in text:
        code = ord(ch)
        if (
            0x0600 <= code <= 0x06FF
            or 0x0750 <= code <= 0x077F
            or 0x08A0 <= code <= 0x08FF
            or 0xFB50 <= code <= 0xFDFF
            or 0xFE70 <= code <= 0xFEFF
        ):
            arabic += 1
        elif 0x41 <= code <= 0x5A or 0x61 <= code <= 0x7A:
            latin += 1
    if latin >= arabic and latin > 0:
        return "english"
    return "auto"


def split_into_phrases(raw_text: str, max_words: int = 26) -> list[str]:
    cleaned = re.sub(r"\[([^\]]+)\]", r"\1", raw_text or "")
    cleaned = " ".join(cleaned.strip().split())
    if not cleaned:
        return []
    if len(cleaned.split()) <= max_words:
        return [cleaned]

    sentences = re.split(r"(?<=[.!؟?;؛])\s+", cleaned)
    phrases: list[str] = []
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        words = sent.split()
        if len(words) <= max_words:
            phrases.append(sent)
            continue
        clauses = re.split(r"(?<=[,،:])\s+", sent)
        buf: list[str] = []
        for clause in clauses:
            cw = clause.split()
            if buf and len(buf) + len(cw) <= max_words:
                buf.extend(cw)
            else:
                if buf:
                    phrases.append(" ".join(buf))
                    buf = []
                while len(cw) > max_words:
                    phrases.append(" ".join(cw[:max_words]))
                    cw = cw[max_words:]
                buf = cw
        if buf:
            phrases.append(" ".join(buf))
    return [p for p in phrases if p.strip()]


def detect_leaked_sibilant_samples(v: np.ndarray, sr: int) -> int:
    win = int(0.020 * sr)
    max_check = min(len(v), int(0.75 * sr))
    if max_check < win * 12:
        return 0
    n_frames = max_check // win
    rms = np.zeros(n_frames)
    zcr = np.zeros(n_frames)
    for i in range(n_frames):
        seg = v[i * win : (i + 1) * win]
        rms[i] = float(np.sqrt(np.mean(seg * seg)))
        if len(seg) > 1:
            zcr[i] = float(np.mean(np.abs(np.diff(np.sign(seg)))) / 2.0)

    sib = [i for i in range(min(n_frames, 14)) if rms[i] > 0.018 and zcr[i] > 0.165]
    if not sib or sib[0] > 6:
        return 0
    burst_end = sib[0]
    while burst_end + 1 < min(n_frames, 16) and rms[burst_end + 1] > 0.016:
        if zcr[burst_end + 1] < 0.09 and rms[burst_end + 1] > 0.055:
            return 0
        burst_end += 1

    gap_start = burst_end + 1
    gap_end = gap_start
    while gap_end < n_frames and rms[gap_end] < 0.024:
        gap_end += 1
    if (gap_end - gap_start) >= 4 and gap_end < n_frames and np.max(rms[gap_end:]) > 0.05:
        return max(gap_start, gap_end - 1) * win
    return 0


def compute_peaks(samples: np.ndarray, bars: int = 72) -> list[float]:
    if len(samples) == 0:
        return [0.06] * bars
    chunks = np.array_split(np.abs(samples), bars)
    raw = np.array([float(np.percentile(c, 92)) if len(c) else 0.0 for c in chunks])
    mx_v = float(np.max(raw)) or 1.0
    return [round(max(0.06, min(1.0, float(v / mx_v))), 3) for v in raw]


class Worker:
    def __init__(self) -> None:
        t0 = time.time()
        self.model = (Qwen3TtsOnnxCloneEngine if WINDOWS else load_tts_model)(str(MODEL_DIR))
        self.sr = int(self.model.sample_rate)
        self.ref_cache: dict[str, tuple[float, mx.array]] = {}
        sys.stderr.write(f"[voice_clone_worker] Model ready in {time.time() - t0:.2f}s (sr={self.sr})\n")
        sys.stderr.flush()

    def get_ref_audio(self, ref_wav: str) -> mx.array:
        p = Path(ref_wav)
        if not p.exists():
            raise FileNotFoundError(f"Reference audio missing: {ref_wav}")
        mtime = p.stat().st_mtime
        cached = self.ref_cache.get(ref_wav)
        if cached and cached[0] == mtime:
            return cached[1]
        arr = load_audio(str(p), sample_rate=self.sr)
        self.ref_cache[ref_wav] = (mtime, arr)
        return arr

    def dsp_filter(self, v: np.ndarray, cfg: dict) -> np.ndarray:
        sr = self.sr
        speed = max(0.55, min(1.80, float(cfg.get("speed", 1.0))))
        pitch_st = max(-6.0, min(6.0, float(cfg.get("pitch_semitones", 0.0))))
        warmth_db = max(-10.0, min(10.0, float(cfg.get("warmth_db", 0.0))))
        presence_db = max(-10.0, min(10.0, float(cfg.get("presence_db", 0.0))))
        gain_db = max(-10.0, min(10.0, float(cfg.get("gain_db", 0.0))))

        filters = ["highpass=f=80"]
        if abs(pitch_st) > 0.01:
            pr = 2.0 ** (pitch_st / 12.0)
            net_tempo = speed / pr
            filters.append(f"asetrate={sr * pr:.2f}")
            filters.append(f"aresample={sr}")
        else:
            net_tempo = speed

        rem = net_tempo
        while rem > 2.0:
            filters.append("atempo=2.0")
            rem /= 2.0
        while rem < 0.5:
            filters.append("atempo=0.5")
            rem /= 0.5
        filters.append(f"atempo={rem:.5f}")

        if abs(warmth_db) > 0.05:
            filters.append(f"bass=g={warmth_db:.2f}:f=145:w=0.6")
        if abs(presence_db) > 0.05:
            filters.append(f"equalizer=f=3400:t=q:w=1.0:g={presence_db:.2f}")
        filters.append("acompressor=threshold=0.09:ratio=2:attack=5:release=100")

        raw = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(sr),
                "-ac",
                "1",
                "-i",
                "-",
                "-af",
                ",".join(filters),
                "-f",
                "f32le",
                "-",
            ],
            input=v.astype("<f4").tobytes(),
            stdout=subprocess.PIPE,
            check=True,
        ).stdout
        proc = np.frombuffer(raw, dtype="<f4").astype(np.float64)
        leveled = np.tanh(proc * 0.12 / max(float(proc.std()), 1e-6))
        if abs(gain_db) > 0.05:
            leveled = np.clip(leveled * (10.0 ** (gain_db / 20.0)), -0.99, 0.99)
        return leveled.astype(np.float32)

    def synthesize(self, req: dict) -> dict:
        text = str(req.get("text", "")).strip()
        ref_wav = str(req["ref_wav"])
        ref_text = str(req["ref_text"]).strip()
        out_path = str(req["output_path"])
        cfg = req.get("settings") or {}

        phrases = split_into_phrases(text, max_words=26)
        if not phrases:
            raise ValueError("No speakable text provided.")

        ref_mx = None if WINDOWS else self.get_ref_audio(ref_wav)
        base_seed = int(cfg.get("seed", 38))
        lang_pref = str(cfg.get("lang_code", "auto"))
        temp = float(cfg.get("temperature", 0.68))
        top_p = float(cfg.get("top_p", 0.93))
        top_k = int(cfg.get("top_k", 40))
        rep_pen = float(cfg.get("repetition_penalty", 1.05))
        max_tok = int(cfg.get("max_tokens", 280))
        pause_sec = max(0.0, min(3.0, float(cfg.get("pause_after", 0.24))))
        auto_clean = bool(cfg.get("auto_clean_sibilant", True))
        ts_ms = max(0, int(cfg.get("trim_start_ms", 0)))
        te_ms = max(0, int(cfg.get("trim_end_ms", 0)))

        sr = self.sr
        parts: list[np.ndarray] = []
        trimmed_total_ms = 0

        for idx, phrase in enumerate(phrases):
            lang = detect_lang(phrase) if lang_pref in ("", "auto") else lang_pref
            # Retry with offset seed once if silence occurs
            seg_raw = None
            for attempt in range(2):
                seed = base_seed + idx + attempt * 37
                params = dict(text=phrase, ref_text=ref_text, temperature=temp,
                              top_k=top_k, top_p=top_p, repetition_penalty=rep_pen)
                if WINDOWS:
                    wave, _, _ = self.model.synthesize(
                        ref_audio=ref_wav, language=lang, seed=seed, max_new_tokens=max_tok, **params
                    )
                    cand = np.asarray(wave, dtype=np.float32).reshape(-1)
                else:
                    mx.random.seed(seed)
                    chunks = list(self.model.generate(
                        ref_audio=ref_mx, lang_code=lang, max_tokens=max_tok, **params
                    ))
                    if not chunks:
                        continue
                    cand = np.concatenate([np.asarray(c.audio).flatten() for c in chunks]).astype(np.float32)
                ix = np.flatnonzero(np.abs(cand) > 0.032)
                if len(ix) > 0:
                    seg_raw = (cand, ix)
                    break

            if seg_raw is None:
                raise RuntimeError(f"Voice clone produced empty audio for phrase {idx + 1}")

            cand, ix = seg_raw
            v = cand[max(0, int(ix[0]) - 1600) : int(ix[-1]) + 2000].astype(np.float64)

            if auto_clean:
                cut = detect_leaked_sibilant_samples(v, sr)
                if 0 < cut < len(v) - int(0.22 * sr):
                    v = v[cut:]
                    trimmed_total_ms += round(cut * 1000 / sr)

            ts = int(ts_ms * sr / 1000)
            te = int(te_ms * sr / 1000)
            if ts + te < len(v) - int(0.15 * sr):
                if ts > 0:
                    v = v[ts:]
                if te > 0:
                    v = v[:-te]

            fi = min(600, len(v) // 4)
            fo = min(900, len(v) // 4)
            if fi > 0:
                v[:fi] *= np.linspace(0, 1, fi)
            if fo > 0:
                v[-fo:] *= np.linspace(1, 0, fo)

            leveled = self.dsp_filter(v, cfg)
            if idx > 0 and pause_sec > 0:
                parts.append(np.zeros(round(pause_sec * sr), dtype=np.float32))
            parts.append(leveled)

        full = np.concatenate(parts).astype("<f4")
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(sr),
                "-ac",
                "1",
                "-i",
                "-",
                "-ar",
                "24000",
                "-c:a",
                "pcm_s16le",
                out_path,
            ],
            input=full.tobytes(),
            check=True,
        )
        return {
            "ok": True,
            "duration_sec": round(len(full) / sr, 2),
            "peaks": compute_peaks(full, bars=72),
            "sibilant_trimmed_ms": trimmed_total_ms,
            "phrases_count": len(phrases),
        }


def send(obj: dict) -> None:
    _PROTO_OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
    _PROTO_OUT.flush()


def main() -> None:
    try:
        worker = Worker()
    except Exception as exc:
        send({"ok": False, "fatal": str(exc)})
        sys.exit(1)

    send({"ok": True, "event": "ready", "sample_rate": worker.sr})

    for raw_line in sys.stdin:
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            req = json.loads(raw_line)
            cmd = req.get("cmd")
            if cmd == "ping":
                send({"ok": True, "pong": True})
            elif cmd == "synthesize":
                t0 = time.time()
                res = worker.synthesize(req)
                res["elapsed_sec"] = round(time.time() - t0, 2)
                send(res)
            elif cmd == "shutdown":
                send({"ok": True, "bye": True})
                break
            else:
                send({"ok": False, "error": f"Unknown command: {cmd}"})
        except Exception as exc:
            send({"ok": False, "error": str(exc)})


if __name__ == "__main__":
    main()
