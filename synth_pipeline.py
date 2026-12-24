"""
Server-side synthesis pipeline: bounded scheduling with cancellation, speech
window analysis, audio-cache housekeeping, warm Piper workers, and the paragraph
chunker used for prewarming.

The chunker and speech-window code mirror the browser's implementation in
index.html. Prewarmed audio is only reused if both sides produce the exact same
chunk text, so change them together.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from array import array
from typing import Callable, Iterable

import anyio.to_thread
import numpy as np
from pydub import effects

log = logging.getLogger("uvicorn.error")

PRIORITY_PLAYBACK = 0
PRIORITY_PREFETCH = 1
PRIORITY_PREWARM = 2


class SynthCancelled(Exception):
    pass


class SynthTimeout(Exception):
    pass


# ── Scheduler ─────────────────────────────────────────────────────────────────

class Job:
    def __init__(self, key: str, payload: tuple, priority: int, seq: int, timeout: float):
        self.key = key
        self.payload = payload
        self.priority = priority
        self.seq = seq
        self.timeout = timeout
        self.waiters = 0
        self.cancel = threading.Event()
        self.future: asyncio.Future = asyncio.get_running_loop().create_future()
        # Abandoned jobs may fail with nobody left to read the exception.
        self.future.add_done_callback(lambda f: f.cancelled() or f.exception())


class Scheduler:
    """Runs at most `concurrency` renders at once, highest priority first.

    Identical in-flight requests share one job. A job with no remaining waiters
    is dropped from the queue, or told to stop if it has already started. A slot
    is only freed once its thread has really exited, so a timed-out render can
    never push the server past its concurrency limit.
    """

    def __init__(self, render: Callable[[Job], None], concurrency: int, timeout: float):
        self._render = render
        self._free = max(1, concurrency)
        self._timeout = timeout
        self._queue: list[Job] = []
        self._jobs: dict[str, Job] = {}
        self._seq = itertools.count()
        self._tasks: set[asyncio.Task] = set()

    async def run(self, key: str, payload: tuple, priority: int) -> None:
        job = self._jobs.get(key)
        if job is None:
            job = Job(key, payload, priority, next(self._seq), self._timeout)
            self._jobs[key] = job
            self._queue.append(job)
        job.priority = min(job.priority, priority)
        job.waiters += 1
        self._dispatch()
        try:
            await asyncio.shield(job.future)
        finally:
            job.waiters -= 1
            if job.waiters == 0 and not job.future.done():
                self._abandon(job)

    def _forget(self, job: Job) -> None:
        if self._jobs.get(job.key) is job:
            del self._jobs[job.key]

    def _abandon(self, job: Job) -> None:
        self._forget(job)
        job.cancel.set()
        if job in self._queue:
            self._queue.remove(job)
            job.future.cancel()

    def _dispatch(self) -> None:
        while self._free > 0 and self._queue:
            job = min(self._queue, key=lambda j: (j.priority, j.seq))
            self._queue.remove(job)
            self._free -= 1
            task = asyncio.create_task(self._execute(job))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _execute(self, job: Job) -> None:
        worker = asyncio.ensure_future(anyio.to_thread.run_sync(self._render, job))
        try:
            try:
                await asyncio.wait_for(asyncio.shield(worker), job.timeout)
            except asyncio.TimeoutError:
                job.cancel.set()
                self._forget(job)
                job.future.set_exception(SynthTimeout())
                await asyncio.wait([worker])
                worker.exception()
            except Exception as exc:
                self._forget(job)
                if not job.future.done():
                    job.future.set_exception(exc)
            else:
                self._forget(job)
                if not job.future.done():
                    job.future.set_result(None)
        finally:
            self._free += 1
            self._dispatch()


# ── Speech window (port of the browser's detectSpeechWindow) ──────────────────

EMPTY_WINDOW = {"start": 0, "end": 0, "internal": [], "speechOnly": 0}
_SILENCE_PEAK = 0.018 * 32768
_MIN_GAP_S = 0.08


def speech_window(path: str) -> dict:
    try:
        with wave.open(path, "rb") as wav:
            sr, channels, width = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
            raw = wav.readframes(wav.getnframes())
        if width != 2:
            return dict(EMPTY_WINDOW)
        data = array("h")
        data.frombytes(raw)
        if sys.byteorder == "big":
            data.byteswap()
        if channels > 1:
            data = data[::channels]
        total = len(data) / sr
        win = max(1, int(sr * 0.02))

        mask = []
        for i in range(0, len(data) - win + 1, win):
            frame = data[i:i + win]
            mask.append(max(max(frame), -min(frame)) < _SILENCE_PEAK)

        gaps: list[dict] = []
        in_gap, gap_start = False, 0
        for k, silent in enumerate(mask):
            if silent and not in_gap:
                gap_start, in_gap = k, True
            elif not silent and in_gap:
                s, e = gap_start * win / sr, k * win / sr
                if e - s >= _MIN_GAP_S:
                    gaps.append({"start": s, "end": e})
                in_gap = False
        if in_gap:
            s = gap_start * win / sr
            if total - s >= _MIN_GAP_S:
                gaps.append({"start": s, "end": total})

        s_start, s_end = 0.0, total
        if gaps and gaps[0]["start"] <= 0.01:
            s_start = gaps.pop(0)["end"]
        if gaps and gaps[-1]["end"] >= total - 0.01:
            s_end = gaps.pop()["start"]

        internal = [g for g in gaps if g["start"] >= s_start and g["end"] <= s_end]
        gap_time = sum(g["end"] - g["start"] for g in internal)
        return {
            "start": max(0.0, s_start - 0.02),
            "end": min(total, s_end + 0.05),
            "internal": internal,
            "speechOnly": max(0.0, (s_end - s_start) - gap_time),
        }
    except Exception:
        return dict(EMPTY_WINDOW)


def window_path(wav_path: str) -> str:
    return wav_path[:-4] + ".json"


def store_window(wav_path: str) -> dict:
    window = speech_window(wav_path)
    target = window_path(wav_path)
    tmp = f"{target}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(window, f)
    os.replace(tmp, target)
    return window


def load_window(wav_path: str) -> dict | None:
    try:
        with open(window_path(wav_path), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ── Cache housekeeping ────────────────────────────────────────────────────────

_SWEEP_GRACE_S = 600
_ORPHAN_TMP_S = 3600


def touch(path: str) -> None:
    try:
        os.utime(path, None)
    except OSError:
        pass


def sweep_cache(cache_dir: str, max_bytes: int) -> int:
    """Evict least-recently-used audio until the cache fits. Returns bytes freed.

    Every cache hit refreshes mtime, so the grace period protects anything that
    is being served or was requested moments ago.
    """
    now = time.time()
    entries, total, freed = [], 0, 0
    with os.scandir(cache_dir) as it:
        for e in it:
            try:
                st = e.stat()
            except OSError:
                continue
            if e.name.startswith("tmp_") or e.name.endswith(".tmp"):
                if now - st.st_mtime > _ORPHAN_TMP_S:
                    _remove(e.path)
            elif e.name.endswith(".wav"):
                entries.append((st.st_mtime, st.st_size, e.path))
                total += st.st_size

    entries.sort()
    for mtime, size, path in entries:
        if total <= max_bytes or now - mtime < _SWEEP_GRACE_S:
            break
        if _remove(path):
            _remove(window_path(path))
            total -= size
            freed += size
    return freed


def _remove(path: str) -> bool:
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def start_cache_sweeper(cache_dir: str, max_mb: int, interval_s: int) -> None:
    if max_mb <= 0:
        return

    def loop() -> None:
        while True:
            try:
                freed = sweep_cache(cache_dir, max_mb * 1024 * 1024)
                if freed:
                    log.info("audio cache sweep freed %.1f MB", freed / 1048576)
            except Exception:
                log.exception("audio cache sweep failed")
            time.sleep(interval_s)

    threading.Thread(target=loop, daemon=True, name="audio-cache-sweep").start()


# ── Warm Piper worker ─────────────────────────────────────────────────────────

def piper_command(executable: str) -> list[str]:
    if sys.platform == "win32" and os.environ.get("MNFZ_DESKTOP") == "1":
        return [executable, "-B", "-X", "utf8", "-u", "-m", "piper"]
    return [executable]


class PiperWorker:
    """A long-lived `piper --output_dir` process holding one model in memory.

    Piper's CLI handles one stdin line per WAV and logs "Wrote <path>" when each
    is finished, in both the 1.2.0 release used in production and later ones.
    """

    _DONE = re.compile(r"Wrote (.+\.wav)\s*$")

    def __init__(self, exec_path: str, model_path: str):
        self._exec = exec_path
        self._model = model_path
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._dir = tempfile.mkdtemp(prefix="mnfz_piper_")

    def start(self) -> None:
        with self._lock:
            self._ensure()

    def _ensure(self) -> subprocess.Popen:
        if self._proc is None or self._proc.poll() is not None:
            self._proc = subprocess.Popen(
                [*piper_command(self._exec), "--model", self._model, "--output_dir", self._dir],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                bufsize=1,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
            )
        return self._proc

    def synthesize(self, text: str, output_path: str, timeout: float,
                   cancel: threading.Event | None = None) -> None:
        if not self._lock.acquire(timeout=timeout):
            raise SynthTimeout()
        try:
            if cancel is not None and cancel.is_set():
                raise SynthCancelled()
            proc = self._ensure()
            watchdog = threading.Timer(timeout, proc.kill)
            watchdog.start()
            try:
                proc.stdin.write(" ".join(text.split()) + "\n")
                proc.stdin.flush()
                for line in proc.stderr:
                    done = self._DONE.search(line)
                    if done:
                        shutil.move(done.group(1), output_path)
                        return
                raise RuntimeError("piper worker exited")
            except (OSError, ValueError) as exc:
                proc.kill()
                raise RuntimeError(f"piper worker failed: {exc}") from exc
            finally:
                watchdog.cancel()
        finally:
            self._lock.release()

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            proc.kill()
        shutil.rmtree(self._dir, ignore_errors=True)


# ── Paragraph planning and chunking (mirrors index.html) ─────────────────────

CHUNK_MIN = 80
CHUNK_MAX = 500

_SENTENCE_END = set(".!؟?:؛")
_SOFT_BREAK = set("،,")
_CLOSERS = "\"'”’»)]}"
_NOT_SENTENCE = re.compile(r"^(?:[A-Za-z]{1,2}\.|[0-9٠-٩۰-۹]+\.|(?:[A-Za-z]\.)+)$")
_NO_SPACE_BEFORE = set("،؛؟!,.:)]}»…٪%")
_NO_SPACE_AFTER = set("([{«")


def compress_dynamic_range(seg, threshold: float = -20.0, ratio: float = 4.0,
                           attack: float = 5.0, release: float = 50.0):
    """pydub's compressor with the same output, minus its per-sample objects."""
    if seg.sample_width != 2 or seg.channels != 1:
        return effects.compress_dynamic_range(seg, threshold, ratio, attack, release)
    samples = np.frombuffer(seg._data, dtype="<i2").astype(np.int64)
    n = len(samples)
    if n == 0:
        return seg

    look = int(seg.frame_count(ms=attack))
    attack_frames = seg.frame_count(ms=attack)
    release_frames = seg.frame_count(ms=release)
    thresh_rms = seg.max_possible_amplitude * 10 ** (threshold / 20)

    energy = np.concatenate(([0], np.cumsum(samples * samples)))[:n]
    index = np.arange(n)
    window_start = np.maximum(index - look, 0)
    rms = np.floor(np.sqrt((energy - energy[window_start]) / np.maximum(index - window_start, 1)))
    over = np.zeros(n)
    audible = rms > 0
    over[audible] = np.maximum(20 * np.log10(rms[audible] / thresh_rms), 0)
    ceiling = (1 - 1 / ratio) * over

    attenuation = 0.0
    curve = [0.0] * n
    for i, (limit, loud) in enumerate(zip(ceiling.tolist(), (rms > thresh_rms).tolist())):
        if loud and attenuation <= limit:
            attenuation = min(attenuation + limit / attack_frames, limit)
        else:
            attenuation = max(attenuation - limit / release_frames, 0.0)
        curve[i] = attenuation

    gain = 10 ** (-np.array(curve) / 20)
    out = np.clip(np.floor(samples * gain), -32768, 32767).astype("<i2")
    return seg._spawn(data=out.tobytes())


class RateLimiter:
    """Per-client token buckets measured in characters. Call from one thread."""

    _MAX_CLIENTS = 10_000

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic):
        self.capacity = float(per_minute)
        self.rate = self.capacity / 60
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}

    def take(self, client: str, amount: int) -> float:
        """Spend `amount`; returns 0 if allowed, else seconds until it would be."""
        if self.capacity <= 0:
            return 0.0
        amount = min(float(amount), self.capacity)
        now = self._clock()
        level, seen = self._buckets.get(client, (self.capacity, now))
        level = min(self.capacity, level + (now - seen) * self.rate)
        if level < amount:
            self._buckets[client] = (level, now)
            return (amount - level) / self.rate
        if client not in self._buckets and len(self._buckets) >= self._MAX_CLIENTS:
            self._forget_idle(now)
        self._buckets[client] = (level - amount, now)
        return 0.0

    def _forget_idle(self, now: float) -> None:
        # A bucket untouched for a minute has refilled, so dropping it is free.
        self._buckets = {c: b for c, b in self._buckets.items() if now - b[1] < 60}


def _js_len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2


def _is_sentence_end(word: str) -> bool:
    if _NOT_SENTENCE.match(word):
        return False
    bare = word.rstrip(_CLOSERS)
    return bool(bare) and bare[-1] in _SENTENCE_END


def _join_words(words: list[str]) -> str:
    out = words[0] if words else ""
    for word in words[1:]:
        out += word if word[0] in _NO_SPACE_BEFORE or out[-1] in _NO_SPACE_AFTER else " " + word
    return out


def split_paragraph(words: list[str]) -> list[str]:
    """Split one paragraph's words into chunk texts, never inside a word."""
    sizes = [_js_len(w) + 1 for w in words]
    remaining = sum(sizes)
    spans: list[tuple[int, int]] = []
    start, size, soft = 0, 0, -1

    for i, word in enumerate(words):
        if size + sizes[i] > CHUNK_MAX and i > start:
            cut = soft if soft >= start else i - 1
            spans.append((start, cut))
            start = cut + 1
            size = sum(sizes[start:i])
            soft = -1
        size += sizes[i]
        remaining -= sizes[i]
        sentence_end = _is_sentence_end(word)
        if sentence_end and size >= CHUNK_MIN and (remaining == 0 or remaining >= CHUNK_MIN):
            spans.append((start, i))
            start, size, soft = i + 1, 0, -1
            continue
        if sentence_end or word.rstrip(_CLOSERS)[-1:] in _SOFT_BREAK:
            soft = i
    if start < len(words):
        spans.append((start, len(words) - 1))

    texts = (_join_words(words[a:b + 1]) for a, b in spans)
    return [t for t in texts if any(ch.isalnum() for ch in t)]


def page_paragraphs(words: list[dict]) -> list[list[str]]:
    paragraphs: list[list[str]] = []
    current_block = None
    for word in words:
        if word.get("skip"):
            continue
        if word["block"] != current_block or not paragraphs:
            paragraphs.append([])
            current_block = word["block"]
        paragraphs[-1].append(word["text"])
    return paragraphs


def first_paragraphs(pages: list[dict], limit: int) -> Iterable[list[str]]:
    count = 0
    for page in pages:
        for paragraph in page_paragraphs(page["words"]):
            if count >= limit:
                return
            count += 1
            yield paragraph


def detect_text_lang(text: str) -> str:
    arabic = latin = 0
    for ch in text:
        code = ord(ch)
        if (0x0600 <= code <= 0x06FF or 0x0750 <= code <= 0x077F or
                0x08A0 <= code <= 0x08FF or 0xFB50 <= code <= 0xFDFF or
                0xFE70 <= code <= 0xFEFF):
            arabic += 1
        elif 0x41 <= code <= 0x5A or 0x61 <= code <= 0x7A:
            latin += 1
    if arabic == 0 and latin == 0:
        return "ar"
    return "en" if latin > arabic else "ar"
