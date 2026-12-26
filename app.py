from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks, HTTPException, Header, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, Response, StreamingResponse, RedirectResponse
from pydantic import BaseModel
from pydub import AudioSegment, effects
import fitz
import asyncio
import subprocess
import shutil
import hashlib
import json
import logging
import os
import re
import threading
import time
import uuid
import unicodedata
import html as _html
import math
import secrets
import urllib.parse
from datetime import datetime, timezone
from collections import Counter, OrderedDict
from contextlib import asynccontextmanager

import anyio.to_thread

_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
DESKTOP = os.environ.get("MNFZ_DESKTOP") == "1"
if not DESKTOP and os.path.isfile(_env_path):
    with open(_env_path, "r", encoding="utf-8") as _envf:
        for _line in _envf:
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _k, _v = _line.split("=", 1)
            _k = _k.strip()
            _v = _v.strip().strip('"').strip("'")
            if _k and _k not in os.environ:
                os.environ[_k] = _v

import azure_voice
import kokoro_voice
import tinyvoca_voice
import voice_clone
import study_buddy
import auth
import synth_pipeline as pipeline

if not DESKTOP:
    auth.init_db()

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(target=_warm_engines, daemon=True, name="tts-warm").start()
    pipeline.start_cache_sweeper(CACHE_DIR, _env_int("AUDIO_CACHE_MAX_MB", 500),
                                 _env_int("AUDIO_CACHE_SWEEP_SECONDS", 300))
    yield
    for worker in _piper_workers.values():
        worker.close()
    voice_clone.close()


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


app = FastAPI(lifespan=lifespan)

MODEL_PATH = os.path.abspath("models/en_US-lessac-medium.onnx")
# Resolve piper: explicit PIPER_EXEC env var → `piper` on PATH (pip install
# piper-tts) → the local dev path. Lets the same code run on a server unchanged.
PIPER_EXEC = (os.environ.get("PIPER_EXEC")
              or shutil.which("piper")
              or os.path.expanduser("~/OpenWebTTS/venv/bin/piper"))
MODELS_DIR = os.path.abspath("models")
CACHE_DIR  = os.path.abspath(os.environ.get("AUDIO_CACHE_DIR", "audio_cache"))
os.makedirs(CACHE_DIR, exist_ok=True)

_BIDI_CONTROL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_NO_SPACE_BEFORE = set("،؛؟!,.:)]}»…٪%")
_NO_SPACE_AFTER = set("([{«")
# Privacy: the render cache holds raw PDF bytes only long enough to rasterize
# page images. Each entry tracks the set of client session-ids (mnfz_sid cookie)
# that uploaded that exact PDF, so /page-image only serves bytes back to the
# session that supplied them — another user can never fetch your pages even if
# they learn the (content-hash) doc_id.
_PDF_RENDER_CACHE: OrderedDict[str, dict] = OrderedDict()  # doc_id -> {"bytes":bytes,"owners":set[str],"password":str}
_PDF_RENDER_CACHE_LOCK = threading.Lock()
_MAX_RENDER_CACHE_DOCS = 24
_PDF_DISK_CACHE_DIR = os.path.abspath(
    os.environ.get("PDF_RENDER_CACHE_DIR", os.path.join(os.path.dirname(CACHE_DIR), "pdf_render_cache"))
)
_PDF_DISK_CACHE_MAX_BYTES = 256 * 1024 * 1024
_PDF_DISK_CACHE_TTL_S = 24 * 3600
os.makedirs(_PDF_DISK_CACHE_DIR, exist_ok=True)
MAX_PDF_BYTES = _env_int("MAX_PDF_BYTES", 50 * 1024 * 1024)
_MIN_RENDER_SCALE = 0.5
_MAX_RENDER_SCALE = 4.5
_SID_COOKIE = "mnfz_sid"
_SID_MAX_AGE = 60 * 60 * 24 * 30  # 30 days
_ANON_EMPTY_OWNER = "__anon_empty__"


ENGINES = ("piper", "kokoro", "azure", "tinyvoca", "voice_clone")
SYNTH_MAX_CHARS = 10_000
SYNTH_MAX_CHUNKS = 32
SYNTH_TIMEOUT_S = _env_int("SYNTH_TIMEOUT_SECONDS", 60)
PREWARM_PARAGRAPHS = _env_int("PREWARM_PARAGRAPHS", 3)
_synth_limit = pipeline.RateLimiter(_env_int("SYNTH_RATE_CHARS_PER_MIN", 30_000))
_azure_limit = pipeline.RateLimiter(_env_int("SYNTH_RATE_AZURE_CHARS_PER_MIN", 6_000))
_fitz_lock = threading.Lock()  # PyMuPDF does not support concurrent use from threads
_SYNTH_PATHS = ("/synthesize", "/synthesize/chunks")
_CACHE_KEY_RE = re.compile(r"[0-9a-f]{64}")

_piper_workers: dict[str, pipeline.PiperWorker] = {}
_piper_workers_lock = threading.Lock()
_first_synth_logged: set[str] = set()


class SynthRequest(BaseModel):
    text:   str
    voice:  str = ""
    engine: str = "piper"


class SynthChunk(SynthRequest):
    id: str


class SynthChunksRequest(BaseModel):
    chunks: list[SynthChunk]
    foreground: bool = False


# ── Helpers ───────────────────────────────────────────────────────────────────

def normalize_wav(path: str) -> None:
    audio = AudioSegment.from_file(path, "wav")
    audio = effects.normalize(audio)
    audio = pipeline.compress_dynamic_range(audio)
    audio.export(path, format="wav")

def cache_key(text: str, voice: str, engine: str, owner: str | None = None) -> str:
    sig = f"::{owner or ''}::{voice_clone.voice_signature(voice, owner=owner)}" if engine == "voice_clone" else ""
    payload = f"{engine}::{voice}{sig}::{text}"
    return hashlib.sha256(payload.encode()).hexdigest()

def cached_path(key: str) -> str:
    return os.path.join(CACHE_DIR, f"{key}.wav")

def cleanup_file(path: str) -> None:
    try:
        os.remove(path)
    except Exception:
        pass

def _disk_pdf_paths(doc_id: str) -> tuple[str, str]:
    return (
        os.path.join(_PDF_DISK_CACHE_DIR, f"{doc_id}.pdf"),
        os.path.join(_PDF_DISK_CACHE_DIR, f"{doc_id}.meta.json"),
    )


def _prune_pdf_disk_cache() -> None:
    try:
        now = time.time()
        items = []
        total = 0
        for name in os.listdir(_PDF_DISK_CACHE_DIR):
            if not name.endswith(".pdf"):
                continue
            p = os.path.join(_PDF_DISK_CACHE_DIR, name)
            try:
                st = os.stat(p)
            except OSError:
                continue
            if now - st.st_mtime > _PDF_DISK_CACHE_TTL_S:
                meta = p[:-4] + ".meta.json"
                cleanup_file(p)
                cleanup_file(meta)
                continue
            total += st.st_size
            items.append((st.st_mtime, st.st_size, p))
        if total > _PDF_DISK_CACHE_MAX_BYTES:
            items.sort()
            for _, sz, p in items:
                if total <= _PDF_DISK_CACHE_MAX_BYTES:
                    break
                cleanup_file(p)
                cleanup_file(p[:-4] + ".meta.json")
                total -= sz
    except Exception:
        pass


def _save_pdf_disk_cache(doc_id: str, pdf_bytes: bytes, owners: set[str], password: str = "") -> None:
    # Keep password-protected PDFs RAM-only so passwords are never written to disk.
    if password or not re.fullmatch(r"[0-9a-f]{64}", doc_id or ""):
        return
    pdf_path, meta_path = _disk_pdf_paths(doc_id)
    try:
        if not os.path.exists(pdf_path):
            tmp_pdf = pdf_path + f".{uuid.uuid4().hex}.tmp"
            with open(tmp_pdf, "wb") as f:
                f.write(pdf_bytes)
            os.replace(tmp_pdf, pdf_path)
        else:
            os.utime(pdf_path, None)
        merged_owners = set(owners)
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as mf:
                    old_meta = json.load(mf)
                merged_owners.update(old_meta.get("owners", []))
            except Exception:
                pass
        tmp_meta = meta_path + f".{uuid.uuid4().hex}.tmp"
        with open(tmp_meta, "w", encoding="utf-8") as mf:
            json.dump({"owners": sorted(merged_owners), "ts": time.time()}, mf)
        os.replace(tmp_meta, meta_path)
        _prune_pdf_disk_cache()
    except Exception:
        pass


def _load_pdf_disk_cache(doc_id: str, owner: str) -> dict | None:
    if not owner or not re.fullmatch(r"[0-9a-f]{64}", doc_id or ""):
        return None
    pdf_path, meta_path = _disk_pdf_paths(doc_id)
    if not (os.path.isfile(pdf_path) and os.path.isfile(meta_path)):
        return None
    try:
        with open(meta_path, "r", encoding="utf-8") as mf:
            meta = json.load(mf)
        owners = set(meta.get("owners") or [])
        if owner not in owners:
            return None
        if time.time() - float(meta.get("ts") or 0) > _PDF_DISK_CACHE_TTL_S:
            return None
        with open(pdf_path, "rb") as pf:
            pdf_bytes = pf.read()
        os.utime(pdf_path, None)
        return {"bytes": pdf_bytes, "owners": owners, "password": "", "doc": None}
    except Exception:
        return None


def remember_pdf_for_render(doc_id: str, pdf_bytes: bytes, owner: str, password: str = "") -> None:
    evicted = []
    owners_copy: set[str] = set()
    with _PDF_RENDER_CACHE_LOCK:
        entry = _PDF_RENDER_CACHE.get(doc_id)
        if entry is None:
            entry = {"bytes": pdf_bytes, "owners": set(), "password": password, "doc": None}
            _PDF_RENDER_CACHE[doc_id] = entry
        elif password:
            entry["password"] = password
        if owner:
            entry["owners"].add(owner)
        owners_copy = set(entry["owners"])
        _PDF_RENDER_CACHE.move_to_end(doc_id)
        while len(_PDF_RENDER_CACHE) > _MAX_RENDER_CACHE_DOCS:
            _, old = _PDF_RENDER_CACHE.popitem(last=False)
            if old.get("doc") is not None:
                evicted.append(old["doc"])
                old["doc"] = None
    _save_pdf_disk_cache(doc_id, pdf_bytes, owners_copy, password=password)
    if evicted:
        with _fitz_lock:
            for d in evicted:
                try:
                    d.close()
                except Exception:
                    pass

def cached_pdf_for_render(doc_id: str, owner: str) -> dict | None:
    with _PDF_RENDER_CACHE_LOCK:
        entry = _PDF_RENDER_CACHE.get(doc_id)
        if entry is not None:
            if not owner or owner not in entry["owners"]:
                return None
            _PDF_RENDER_CACHE.move_to_end(doc_id)
            return entry
    # Reload seamlessly from disk cache after container restart / RAM eviction (owner-checked).
    reloaded = _load_pdf_disk_cache(doc_id, owner)
    if reloaded is None:
        return None
    evicted = []
    with _PDF_RENDER_CACHE_LOCK:
        existing = _PDF_RENDER_CACHE.get(doc_id)
        if existing is not None:
            existing["owners"].update(reloaded["owners"])
            _PDF_RENDER_CACHE.move_to_end(doc_id)
            return existing
        _PDF_RENDER_CACHE[doc_id] = reloaded
        _PDF_RENDER_CACHE.move_to_end(doc_id)
        while len(_PDF_RENDER_CACHE) > _MAX_RENDER_CACHE_DOCS:
            _, old = _PDF_RENDER_CACHE.popitem(last=False)
            if old.get("doc") is not None:
                evicted.append(old["doc"])
                old["doc"] = None
    if evicted:
        with _fitz_lock:
            for d in evicted:
                try:
                    d.close()
                except Exception:
                    pass
    return reloaded

def _client_sid(request: Request) -> str:
    """Return the caller's existing mnfz_sid cookie, or '' if not set."""
    return request.cookies.get(_SID_COOKIE, "") or ""

def _set_sid_cookie(response: Response, request: Request, sid: str) -> None:
    response.set_cookie(
        _SID_COOKIE, sid,
        max_age=_SID_MAX_AGE, httponly=True, samesite="lax",
        secure=(request.url.scheme == "https"),
    )

def _voice_owner(request: Request, authorization: str | None = None, *, mint: bool = False) -> tuple[str | None, str | None]:
    """Resolve the private voice-clone namespace for this caller.
    Desktop mode is single-user local (owner=None). Cloud mode isolates profiles
    per signed-in user or per HttpOnly mnfz_sid session cookie so visitors never
    see, play, edit, or delete another person's voice recordings."""
    if DESKTOP:
        return None, None
    if authorization and authorization.startswith("Bearer "):
        payload = auth.verify_app_token(authorization[7:])
        if payload and payload.get("sub"):
            return f"u_{payload['sub']}", None
    sid = _client_sid(request)
    if sid:
        return f"s_{sid}", None
    if mint:
        new_sid = uuid.uuid4().hex
        return f"s_{new_sid}", new_sid
    return _ANON_EMPTY_OWNER, None

def normalize_arabic_text(text: str) -> str:
    """Convert Arabic Presentation Forms (U+FB50-FDFF, U+FE70-FEFF) into standard
    Arabic letters (U+0600-06FF) while leaving Latin/math symbols untouched."""
    if not text:
        return ""
    if not any((0xFB50 <= ord(ch) <= 0xFDFF) or (0xFE70 <= ord(ch) <= 0xFEFF) for ch in text):
        return unicodedata.normalize("NFC", text)
    out = []
    for ch in text:
        cp = ord(ch)
        if (0xFB50 <= cp <= 0xFDFF) or (0xFE70 <= cp <= 0xFEFF):
            out.append(unicodedata.normalize("NFKC", ch))
        else:
            out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def clean_extracted_text(text: str) -> str:
    return _BIDI_CONTROL_RE.sub("", normalize_arabic_text(text or "")).strip()

def join_extracted_tokens(tokens: list[str]) -> str:
    cleaned = [clean_extracted_text(token) for token in tokens]
    cleaned = [token for token in cleaned if token]
    if not cleaned:
        return ""

    out = cleaned[0]
    for token in cleaned[1:]:
        if token[0] in _NO_SPACE_BEFORE or out[-1] in _NO_SPACE_AFTER:
            out += token
        else:
            out += " " + token
    return out

def _piper_worker(model_path: str) -> pipeline.PiperWorker | None:
    if os.environ.get("PIPER_WARM", "1") == "0":
        return None
    with _piper_workers_lock:
        worker = _piper_workers.get(model_path)
        if worker is None:
            worker = _piper_workers[model_path] = pipeline.PiperWorker(PIPER_EXEC, model_path)
        return worker

def piper_synth(text: str, voice: str, output_path: str,
                cancel: threading.Event | None = None) -> None:
    model_path = MODEL_PATH
    if voice:
        candidate = os.path.join(MODELS_DIR, voice + ".onnx")
        if os.path.isfile(candidate):
            model_path = candidate

    worker = _piper_worker(model_path)
    if worker is not None:
        try:
            worker.synthesize(text, output_path, SYNTH_TIMEOUT_S, cancel)
            return
        except RuntimeError as e:
            if cancel is not None and cancel.is_set():
                raise pipeline.SynthCancelled() from e
            log.warning("Warm piper worker unavailable, running one-shot: %s", e)

    proc = subprocess.Popen(
        [*pipeline.piper_command(PIPER_EXEC), "--model", model_path, "--output_file", output_path],
        stdin=subprocess.PIPE,
    )
    deadline = time.monotonic() + SYNTH_TIMEOUT_S
    payload = text.encode("utf-8")
    while True:
        try:
            proc.communicate(input=payload, timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            payload = None
            if (cancel is not None and cancel.is_set()) or time.monotonic() > deadline:
                proc.kill()
                proc.wait()
                raise pipeline.SynthCancelled()
    if proc.returncode != 0:
        raise RuntimeError(f"piper exited with status {proc.returncode}")

def _warm_engines() -> None:
    """Load models once at startup so the first listener doesn't pay for it."""
    started = time.perf_counter()
    try:
        for name in sorted(os.listdir(MODELS_DIR)):
            if name.endswith(".onnx"):
                worker = _piper_worker(os.path.join(MODELS_DIR, name))
                if worker is not None:
                    worker.start()
    except Exception as e:
        log.warning("Piper warm-up skipped: %s", e)
    try:
        if kokoro_voice.is_available():
            kokoro_voice.warm()
    except Exception as e:
        log.warning("Kokoro warm-up skipped: %s", e)
    try:
        if tinyvoca_voice.is_available():
            tinyvoca_voice.warm()
    except Exception as e:
        log.warning("tiny-voca warm-up skipped: %s", e)
    try:
        if voice_clone.is_available():
            voice_clone.warm()
    except Exception as e:
        log.warning("voice-clone warm-up skipped: %s", e)
    log.info("TTS engines warmed in %.2fs", time.perf_counter() - started)

def _tinyvoca_synth(text: str, voice: str, output_path: str, cancel: threading.Event) -> None:
    # tiny-voca only reads Arabic, so other text goes to the Piper voice for its language.
    if pipeline.detect_text_lang(text) == "ar":
        try:
            tinyvoca_voice.synthesize(text, voice, output_path, should_cancel=cancel.is_set)
            return
        except tinyvoca_voice.NothingToSay:
            pass
    voice = _piper_voice_for(text)
    if voice is None:
        raise RuntimeError("No voice can read this text")
    piper_synth(text, voice, output_path, cancel)

def _render_job(job: pipeline.Job) -> None:
    """Thread-pool body of one synthesis: engine, normalize, window, publish."""
    if len(job.payload) == 4:
        text, voice, engine, owner = job.payload
    else:
        text, voice, engine = job.payload
        owner = None
    dest = cached_path(job.key)
    tmp = os.path.join(CACHE_DIR, f"tmp_{uuid.uuid4().hex}.wav")
    started = time.perf_counter()
    try:
        if engine == "kokoro":
            kokoro_voice.synthesize(text, voice, tmp, should_cancel=job.cancel.is_set)
        elif engine == "azure":
            azure_voice.synthesize(text, voice, tmp, timeout=SYNTH_TIMEOUT_S)
        elif engine == "tinyvoca":
            _tinyvoca_synth(text, voice, tmp, job.cancel)
        elif engine == "voice_clone":
            voice_clone.synthesize(text, voice, tmp, should_cancel=job.cancel.is_set, owner=owner)
        else:
            piper_synth(text, voice, tmp, job.cancel)
        if job.cancel.is_set():
            raise pipeline.SynthCancelled()
        normalize_wav(tmp)
        pipeline.store_window(tmp)
        os.replace(pipeline.window_path(tmp), pipeline.window_path(dest))
        os.replace(tmp, dest)
    finally:
        cleanup_file(tmp)
        cleanup_file(pipeline.window_path(tmp))
    if engine not in _first_synth_logged:
        _first_synth_logged.add(engine)
        log.info("First %s synth took %.2fs (%d chars)", engine, time.perf_counter() - started, len(text))

_scheduler = pipeline.Scheduler(_render_job, _env_int("SYNTH_CONCURRENCY", 2), SYNTH_TIMEOUT_S)


# ── Auth Routes ───────────────────────────────────────────────────────────────

class GoogleAuthRequest(BaseModel):
    credential: str
    nonce: str = ""

@app.post("/auth/google")
async def google_auth(req: GoogleAuthRequest):
    payload = auth.verify_google_token(req.credential)
    if payload is None:
        return JSONResponse({"error": "Invalid Google token"}, status_code=401)

    # Verify nonce if provided
    if req.nonce and payload.get("nonce") != req.nonce:
        return JSONResponse({"error": "Nonce mismatch"}, status_code=401)

    user = auth.get_or_create_user(payload)
    token = auth.create_app_token(user)
    return {
        "token": token,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "picture": user.get("picture", ""),
        },
    }

def _require_user(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    payload = auth.verify_app_token(authorization[7:])
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return payload

@app.get("/auth/me")
async def get_me(authorization: str | None = Header(None)):
    user = _require_user(authorization)
    return {"user": user}

@app.get("/user/docs")
async def list_user_docs(authorization: str | None = Header(None)):
    user = _require_user(authorization)
    docs = auth.get_user_docs(int(user["sub"]))
    return {"docs": docs}

class SaveDocRequest(BaseModel):
    doc_id: str
    filename: str
    page_count: int = 0
    file_size: int = 0

@app.post("/user/docs")
async def save_user_doc(req: SaveDocRequest, authorization: str | None = Header(None)):
    user = _require_user(authorization)
    auth.save_user_doc(int(user["sub"]), req.doc_id, req.filename,
                       req.page_count, req.file_size)
    return {"ok": True}

@app.get("/user/docs/{doc_id}/file")
async def get_user_doc_file(doc_id: str, request: Request, authorization: str | None = Header(None)):
    """Download a signed-in user's persisted PDF binary so it reopens cleanly on any browser/device."""
    owner, _ = _workspace_owner(request, authorization, mint=False)
    if not owner or not owner.startswith("u:"):
        raise HTTPException(status_code=401, detail="Sign in required")
    user_id = int(owner.removeprefix("u:"))
    pdf_bytes = auth.read_user_pdf_file(user_id, doc_id)
    if not pdf_bytes:
        raise HTTPException(status_code=404, detail="Saved PDF file not found in cloud library.")
    # Also bind this browser session cookie to the PDF render cache immediately
    existing_sid = _client_sid(request)
    sid = existing_sid or uuid.uuid4().hex
    remember_pdf_for_render(doc_id, pdf_bytes, sid)
    resp = Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Cache-Control": "private, no-store"},
    )
    if not existing_sid:
        _set_sid_cookie(resp, request, sid)
    return resp


@app.delete("/user/docs/{doc_id}")
async def delete_user_doc_route(doc_id: str, authorization: str | None = Header(None)):
    user = _require_user(authorization)
    auth.delete_user_doc(int(user["sub"]), doc_id)
    return {"ok": True}

class SaveProgressRequest(BaseModel):
    doc_id: str
    current_page: int
    scroll_offset: float = 0

@app.post("/user/progress")
async def save_progress(req: SaveProgressRequest, authorization: str | None = Header(None)):
    user = _require_user(authorization)
    auth.save_reading_progress(int(user["sub"]), req.doc_id,
                               req.current_page, req.scroll_offset)
    return {"ok": True}

@app.get("/user/progress/{doc_id}")
async def get_progress(doc_id: str, authorization: str | None = Header(None)):
    user = _require_user(authorization)
    progress = auth.get_reading_progress(int(user["sub"]), doc_id)
    return {"progress": progress}


class SavePreferencesRequest(BaseModel):
    voice: str = ""
    engine: str = "piper"
    theme: str = "light"
    lang: str = "ar"

@app.post("/user/preferences")
async def save_prefs(req: SavePreferencesRequest, authorization: str | None = Header(None)):
    user = _require_user(authorization)
    auth.save_preferences(int(user["sub"]), req.voice, req.engine, req.theme, req.lang)
    return {"ok": True}

@app.get("/user/preferences")
async def get_prefs(authorization: str | None = Header(None)):
    user = _require_user(authorization)
    prefs = auth.get_preferences(int(user["sub"]))
    return {"preferences": prefs}


# ── Spaces, Chapters & Synced Anchored Notes (Phase 1) ───────────────────────

def _workspace_owner(request: Request, authorization: str | None = None, *, mint: bool = True) -> tuple[str, str | None]:
    """Resolve owner_key for Mnfz Agent Workspaces, Chapters, Notes & Search.
    Supports Desktop ('local'), Personal Agent API Tokens ('mnfz_pat_...'),
    signed-in Google JWT ('u:<id>'), and anonymous Cloud sessions ('s:<mnfz_sid>')."""
    if DESKTOP:
        return "local", None
    raw_bearer = ""
    if authorization and authorization.startswith("Bearer "):
        raw_bearer = authorization[7:].strip()
    x_tok = (request.headers.get("x-mnfz-token") or "").strip()
    pat = raw_bearer if raw_bearer.startswith("mnfz_pat_") else (x_tok if x_tok.startswith("mnfz_pat_") else "")
    if pat:
        pat_owner = auth.resolve_agent_token_owner(pat)
        if pat_owner:
            return pat_owner, None
        raise HTTPException(status_code=401, detail="Invalid or revoked Mnfz Agent token")
    if raw_bearer:
        payload = auth.verify_app_token(raw_bearer)
        if payload and payload.get("sub"):
            return f"u:{payload['sub']}", None
    sid = _client_sid(request)
    if sid:
        return f"s:{sid}", None
    if mint:
        new_sid = uuid.uuid4().hex
        return f"s:{new_sid}", new_sid
    return "", None


def _attach_sid_if_minted(payload: dict, request: Request, minted_sid: str | None, status_code: int = 200):
    resp = JSONResponse(payload, status_code=status_code)
    if minted_sid:
        _set_sid_cookie(resp, request, minted_sid)
    return resp


class SpaceCreateRequest(BaseModel):
    name: str
    description: str = ""
    color: str = "#1a73e8"


class SpaceUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    color: str | None = None


class SpaceAddDocRequest(BaseModel):
    doc_id: str
    server_doc_id: str = ""
    filename: str = ""
    total_pages: int = 0


class ChapterItem(BaseModel):
    title: str
    page: int
    level: int = 1


class SaveChaptersRequest(BaseModel):
    chapters: list[ChapterItem] = []


class AnchoredNoteRequest(BaseModel):
    id: str = ""
    doc_id: str
    space_id: str = ""
    page: int | None = None
    chapter_hint: str = ""
    startIdx: int | None = None
    endIdx: int | None = None
    quote: str = ""
    text: str = ""
    tag: str = ""
    layerId: str = "highlights"
    source: str = "user"
    ts: int | None = None


class SyncNotesRequest(BaseModel):
    doc_id: str
    space_id: str = ""
    notes: list[AnchoredNoteRequest] = []


@app.get("/api/spaces")
async def api_list_spaces(request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    spaces = auth.list_spaces(owner)
    return _attach_sid_if_minted({"spaces": spaces}, request, minted)


@app.post("/api/spaces")
async def api_create_space(req: SpaceCreateRequest, request: Request, authorization: str | None = Header(None)):
    if not (req.name or "").strip():
        return JSONResponse({"error": "Space name is required."}, status_code=400)
    owner, minted = _workspace_owner(request, authorization, mint=True)
    space = auth.create_space(owner, req.name, req.description, req.color)
    return _attach_sid_if_minted({"ok": True, "space": space}, request, minted)


@app.get("/api/spaces/{space_id}")
async def api_get_space(space_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    detail = auth.get_space_detail(owner, space_id)
    if detail is None:
        return _attach_sid_if_minted({"error": "Space not found"}, request, minted, status_code=404)
    return _attach_sid_if_minted({"space": detail}, request, minted)


@app.patch("/api/spaces/{space_id}")
async def api_update_space(space_id: str, req: SpaceUpdateRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    updated = auth.update_space(owner, space_id, name=req.name, description=req.description, color=req.color)
    if updated is None:
        return _attach_sid_if_minted({"error": "Space not found"}, request, minted, status_code=404)
    return _attach_sid_if_minted({"ok": True, "space": updated}, request, minted)


@app.delete("/api/spaces/{space_id}")
async def api_delete_space(space_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.delete_space(owner, space_id)
    if not ok:
        return _attach_sid_if_minted({"error": "Space not found"}, request, minted, status_code=404)
    return _attach_sid_if_minted({"ok": True}, request, minted)


@app.post("/api/spaces/{space_id}/docs")
async def api_add_doc_to_space(space_id: str, req: SpaceAddDocRequest, request: Request, authorization: str | None = Header(None)):
    if not (req.doc_id or "").strip():
        return JSONResponse({"error": "doc_id is required."}, status_code=400)
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.add_doc_to_space(owner, space_id, req.doc_id, req.filename, req.server_doc_id, req.total_pages)
    if not ok:
        return _attach_sid_if_minted({"error": "Space not found"}, request, minted, status_code=404)
    return _attach_sid_if_minted({"ok": True}, request, minted)


@app.delete("/api/spaces/{space_id}/docs/{doc_id}")
async def api_remove_doc_from_space(space_id: str, doc_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.remove_doc_from_space(owner, space_id, doc_id)
    return _attach_sid_if_minted({"ok": ok}, request, minted)


@app.get("/api/docs/{doc_id}/chapters")
async def api_get_doc_chapters(doc_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    chapters = auth.get_doc_chapters(owner, doc_id)
    return _attach_sid_if_minted({"doc_id": doc_id, "chapters": chapters}, request, minted)


@app.post("/api/docs/{doc_id}/chapters")
async def api_save_doc_chapters(doc_id: str, req: SaveChaptersRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    saved = auth.save_doc_chapters(owner, doc_id, [c.model_dump() for c in req.chapters])
    return _attach_sid_if_minted({"ok": True, "count": saved}, request, minted)


@app.get("/api/notes")
async def api_list_notes(request: Request, doc_id: str = "", space_id: str = "", authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    notes = auth.list_anchored_notes(owner, doc_id=doc_id, space_id=space_id)
    return _attach_sid_if_minted({"notes": notes}, request, minted)


@app.post("/api/notes")
async def api_upsert_note(req: AnchoredNoteRequest, request: Request, authorization: str | None = Header(None)):
    if not (req.doc_id or "").strip():
        return JSONResponse({"error": "doc_id is required."}, status_code=400)
    owner, minted = _workspace_owner(request, authorization, mint=True)
    note, resolved_chapter = auth.upsert_anchored_note(
        owner_key=owner,
        doc_id=req.doc_id,
        page=req.page,
        text=req.text,
        quote=req.quote,
        tag=req.tag,
        layer_id=req.layerId,
        source=req.source,
        space_id=req.space_id,
        chapter_hint=req.chapter_hint,
        note_id=req.id,
        start_idx=req.startIdx,
        end_idx=req.endIdx,
        ts_ms=req.ts,
    )
    return _attach_sid_if_minted(
        {"ok": True, "note": note, "resolved_chapter": resolved_chapter, "deep_link": note["deep_link"]},
        request,
        minted,
    )


@app.delete("/api/notes/{note_id}")
async def api_delete_note(note_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.delete_anchored_note(owner, note_id)
    return _attach_sid_if_minted({"ok": ok}, request, minted)


@app.post("/api/notes/sync")
async def api_sync_notes(req: SyncNotesRequest, request: Request, authorization: str | None = Header(None)):
    """Two-way merge: upserts client notes for doc_id and returns the unified list (including agent/Space notes)."""
    if not (req.doc_id or "").strip():
        return JSONResponse({"error": "doc_id is required."}, status_code=400)
    owner, minted = _workspace_owner(request, authorization, mint=True)
    for item in req.notes[:300]:
        auth.upsert_anchored_note(
            owner_key=owner,
            doc_id=req.doc_id,
            page=item.page,
            text=item.text,
            quote=item.quote,
            tag=item.tag,
            layer_id=item.layerId,
            source=item.source,
            space_id=item.space_id or req.space_id,
            chapter_hint=item.chapter_hint,
            note_id=item.id,
            start_idx=item.startIdx,
            end_idx=item.endIdx,
            ts_ms=item.ts,
        )
    merged = auth.list_anchored_notes(owner, doc_id=req.doc_id)
    return _attach_sid_if_minted({"ok": True, "notes": merged}, request, minted)


class CreateAgentTokenRequest(BaseModel):
    label: str = "WhatsApp / Hermes Agent"


@app.get("/api/agent/tokens")
async def api_list_agent_tokens(request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    return _attach_sid_if_minted({"tokens": auth.list_agent_tokens(owner)}, request, minted)


@app.post("/api/agent/tokens")
async def api_create_agent_token(req: CreateAgentTokenRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    tok = auth.create_agent_token(owner, label=req.label)
    return _attach_sid_if_minted({"ok": True, "token": tok}, request, minted)


@app.delete("/api/agent/tokens/{token_id}")
async def api_revoke_agent_token(token_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.revoke_agent_token(owner, token_id)
    return _attach_sid_if_minted({"ok": ok}, request, minted)


@app.get("/api/spaces/{space_id}/search")
async def api_search_space(space_id: str, request: Request, q: str = "", limit: int = 12,
                           authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    hits = auth.search_space_content(owner, space_id, q, limit=limit)
    return _attach_sid_if_minted({"space_id": space_id, "query": q, "hits": hits}, request, minted)


@app.get("/api/docs/{doc_id}/pages")
async def api_read_doc_pages(doc_id: str, request: Request, start: int = 1, end: int = 5,
                             authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    pages = auth.get_doc_pages_text(owner, doc_id, start_page=start, end_page=end)
    return _attach_sid_if_minted({"doc_id": doc_id, "start": start, "end": end, "pages": pages}, request, minted)


@app.get("/api/agent/hermes-skill.zip")
def download_hermes_skill_zip():
    """Serve the open-source hermes-skill/mnfz-reader/ bundle as a ready-to-extract ZIP."""
    import io
    import zipfile
    from pathlib import Path
    skill_dir = Path(__file__).resolve().parent / "hermes-skill" / "mnfz-reader"
    if not skill_dir.is_dir():
        raise HTTPException(status_code=404, detail="Hermes skill bundle not found")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(skill_dir.rglob("*")):
            if not path.is_file() or path.name.startswith(".") or "__pycache__" in path.parts:
                continue
            zf.write(path, arcname=f"mnfz-reader/{path.relative_to(skill_dir).as_posix()}")
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="mnfz-reader-hermes-skill.zip"',
            "Cache-Control": "public, max-age=300",
        },
    )


# ── Server-Managed WhatsApp Bridge (Zero-Setup Non-Technical UX) ─────────────

_WA_BOT_NUMBER = re.sub(r"[^\d]", "", os.environ.get("MNFZ_WHATSAPP_NUMBER", ""))
_WA_VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "mnfz-whatsapp-verify")
_WA_ACCESS_TOKEN = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
_WA_PHONE_NUMBER_ID = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
_PUBLIC_BASE_URL = (os.environ.get("MNFZ_PUBLIC_URL") or "https://mnfz.tech").rstrip("/")

_WA_NOTE_INTENT_RE = re.compile(
    r"(?:add|pin|save|put|write|create)\s+(?:a\s+)?note|(?:أضف|ثبّت|ثبت|سجّل|سجل|اكتب)\s+ملاحظة",
    re.IGNORECASE,
)
_WA_TARGET_RE = re.compile(
    r"(?:chapter|ch\.?|section|part|page|p\.?|الفصل|الباب|صفحة)\s*"
    r"([0-9٠-٩]+(?:\.[0-9٠-٩]+)?|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"الأول|الاول|الثاني|الثالث|الرابع|الخامس|السادس|السابع|الثامن|التاسع|العاشر)",
    re.IGNORECASE,
)


def _wa_build_status_payload(owner: str) -> dict:
    info = auth.get_whatsapp_link(owner)
    if not info.get("link_code"):
        info = auth.create_or_refresh_whatsapp_code(owner)
    from urllib.parse import quote
    bot_num = _WA_BOT_NUMBER
    wa_link = f"https://wa.me/{bot_num}?text={quote(info['link_code'])}" if bot_num and info.get("link_code") else ""
    return {
        "status": info.get("status", "disconnected"),
        "phone": info.get("phone", ""),
        "link_code": info.get("link_code", ""),
        "bot_number": ("+" + bot_num) if bot_num else "",
        "wa_link": wa_link,
        "gateway_configured": bool(bot_num),
    }


def _handle_whatsapp_message(owner_key: str, text: str, doc_id_override: str = "", space_id_override: str = "") -> dict:
    """Process an incoming WhatsApp text/voice message for an authenticated Mnfz owner."""
    raw = (text or "").strip()
    is_ar = bool(re.search(r"[\u0600-\u06FF]", raw))
    if not raw:
        return {"reply": "أرسل ملاحظة أو سؤالاً عن كتبك." if is_ar else "Send a note or question about your books."}

    latest = auth.get_latest_owner_doc(owner_key) or {}
    target_doc = (doc_id_override or latest.get("doc_id") or "").strip()
    target_space = (space_id_override or latest.get("space_id") or "").strip()

    # 1. Pin note to chapter or page directly onto the PDF margin!
    if _WA_NOTE_INTENT_RE.search(raw):
        if not target_doc:
            return {
                "reply": (
                    "افتح ملف PDF في mnfz.tech أولاً لأثبّت ملاحظتك على الصفحة المناسبة."
                    if is_ar
                    else "Open a PDF on mnfz.tech first so I know which book to pin your note onto."
                ),
            }
        m_target = _WA_TARGET_RE.search(raw)
        target_raw = m_target.group(0).strip() if m_target else ""
        is_page = bool(re.match(r"^(?:page|p\.?|صفحة)", target_raw, re.IGNORECASE))
        ar_digits = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
        pure_page = int(m_target.group(1).translate(ar_digits).split(".")[0]) if (is_page and m_target and re.search(r"[0-9٠-٩]", m_target.group(1))) else None
        if ":" in raw and raw.index(":") < len(raw) - 2:
            note_body = raw.split(":", 1)[1].strip()
        else:
            note_body = _WA_NOTE_INTENT_RE.sub("", raw)
            if target_raw:
                note_body = note_body.replace(target_raw, "", 1)
            note_body = re.sub(r"^\s*(?:to|on|for|about|in|على|في|عن|لـ|ل)\s+", "", note_body, flags=re.I).strip() or raw

        note, resolved_ch = auth.upsert_anchored_note(
            owner_key=owner_key,
            doc_id=target_doc,
            page=pure_page,
            chapter_hint="" if pure_page else target_raw,
            text=note_body,
            source="whatsapp",
            space_id=target_space,
        )
        abs_url = f"{_PUBLIC_BASE_URL}{note['deep_link']}"
        ch_part = f" ({resolved_ch})" if resolved_ch else (f" ({target_raw})" if target_raw else "")
        reply = (
            f"تم تثبيت ملاحظتك على صفحة {note['page']}{ch_part} في منفذ:\n{abs_url}"
            if is_ar
            else f"Pinned your note to Page {note['page']}{ch_part} in Mnfz:\n{abs_url}"
        )
        return {"reply": reply, "note": note, "deep_link": note["deep_link"], "url": abs_url}

    # 2. Search across spaces or list recent notes
    spaces = auth.list_spaces(owner_key)
    for sp in spaces[:3]:
        hits = auth.search_space_content(owner_key, sp["id"], raw, limit=3)
        if hits:
            lines = [f"نتائج من «{sp['name']}»:" if is_ar else f"Matches in \"{sp['name']}\":"]
            for h in hits:
                lines.append(f"• Page {h['page']}: {h['snippet'][:140]}...\n  {_PUBLIC_BASE_URL}{h['deep_link']}")
            return {"reply": "\n".join(lines), "hits": hits}

    # 3. Fallback: friendly study reply with latest notes context
    notes = auth.list_anchored_notes(owner_key, doc_id=target_doc)[:5]
    if notes:
        top = notes[0]
        abs_url = f"{_PUBLIC_BASE_URL}{top['deep_link']}"
        reply = (
            f"لديك {len(notes)} ملاحظات محفوظة. أحدثها في صفحة {top['page']}:\n«{top['text'][:140]}»\nافتحها هنا: {abs_url}"
            if is_ar
            else f"You have {len(notes)} saved notes. Latest on Page {top['page']}:\n\"{top['text'][:140]}\"\nOpen in Mnfz: {abs_url}"
        )
        return {"reply": reply, "url": abs_url}

    return {
        "reply": (
            "أنا وكيل منفذ! أرسل مثلاً: «أضف ملاحظة للفصل 6: مراجعة النتائج» وسأثبتها على صفحة الـ PDF وأرسل لك الرابط."
            if is_ar
            else "I'm your Mnfz Agent! Try sending: \"Add a note to Chapter 6: check the methodology\" and I'll pin it directly to your PDF page with a link."
        ),
    }


def _send_meta_whatsapp_reply(to_phone: str, message_text: str) -> None:
    if not (_WA_ACCESS_TOKEN and _WA_PHONE_NUMBER_ID and to_phone):
        return
    import urllib.request
    digits = re.sub(r"[^\d]", "", to_phone)
    url = f"https://graph.facebook.com/v20.0/{_WA_PHONE_NUMBER_ID}/messages"
    payload = json.dumps({
        "messaging_product": "whatsapp",
        "to": digits,
        "type": "text",
        "text": {"body": message_text[:4000]},
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, method="POST",
        headers={"Authorization": f"Bearer {_WA_ACCESS_TOKEN}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15):
            pass
    except Exception as exc:
        log.warning("Meta WhatsApp reply failed: %s", exc)


class WhatsAppConnectRequest(BaseModel):
    phone: str = ""


class WhatsAppTestRequest(BaseModel):
    message: str
    doc_id: str = ""
    space_id: str = ""


@app.get("/api/whatsapp/status")
async def api_whatsapp_status(request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    return _attach_sid_if_minted(_wa_build_status_payload(owner), request, minted)


@app.post("/api/whatsapp/connect")
async def api_whatsapp_connect(req: WhatsAppConnectRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    phone = (req.phone or "").strip()
    if phone and not auth._normalize_phone(phone):
        return _attach_sid_if_minted({"error": "Please enter a valid WhatsApp phone number with country code (e.g. +44... or +966...)."}, request, minted, status_code=400)
    auth.create_or_refresh_whatsapp_code(owner, phone_hint=phone)
    return _attach_sid_if_minted({"ok": True, **_wa_build_status_payload(owner)}, request, minted)


@app.delete("/api/whatsapp/disconnect")
async def api_whatsapp_disconnect(request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    auth.disconnect_whatsapp_link(owner)
    return _attach_sid_if_minted({"ok": True, **_wa_build_status_payload(owner)}, request, minted)


@app.post("/api/whatsapp/test")
async def api_whatsapp_test(req: WhatsAppTestRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    res = _handle_whatsapp_message(owner, req.message, doc_id_override=req.doc_id, space_id_override=req.space_id)
    return _attach_sid_if_minted({"ok": True, **res}, request, minted)


@app.get("/api/whatsapp/webhook")
async def api_whatsapp_webhook_verify(request: Request):
    """Meta WhatsApp Cloud API webhook verification handshake."""
    mode = request.query_params.get("hub.mode", "")
    token = request.query_params.get("hub.verify_token", "")
    challenge = request.query_params.get("hub.challenge", "")
    if mode == "subscribe" and token == _WA_VERIFY_TOKEN:
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="Invalid verify token")


@app.post("/api/whatsapp/webhook")
async def api_whatsapp_webhook_incoming(request: Request):
    """Handles both Meta WhatsApp Cloud API JSON payloads and Twilio WhatsApp form webhooks."""
    ctype = (request.headers.get("content-type") or "").lower()
    incoming: list[tuple[str, str]] = []
    is_twilio = False

    if "application/x-www-form-urlencoded" in ctype or "multipart/form-data" in ctype:
        is_twilio = True
        form = await request.form()
        from_raw = str(form.get("From") or "").replace("whatsapp:", "").strip()
        body_txt = str(form.get("Body") or "").strip()
        if from_raw and body_txt:
            incoming.append((from_raw, body_txt))
    else:
        try:
            data = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "Invalid payload"}, status_code=400)
        for entry in (data.get("entry") or []):
            for ch in (entry.get("changes") or []):
                val = ch.get("value") or {}
                for msg in (val.get("messages") or []):
                    sender = str(msg.get("from") or "")
                    txt = (msg.get("text") or {}).get("body") or ""
                    if sender and txt:
                        incoming.append((sender, txt))

    replies = []
    for sender, body_txt in incoming:
        code_m = re.search(r"\bLINK-[A-Z0-9]{6}\b", body_txt.upper())
        if code_m:
            linked_owner = auth.verify_whatsapp_link_code(sender, code_m.group(0))
            if linked_owner:
                rep = "Connected to Mnfz! Send any message like 'Add a note to Chapter 6: ...' and it will appear right on your PDF page."
            else:
                rep = "That linking code was not recognized or has expired. Open Connect WhatsApp in mnfz.tech to get a fresh code."
        else:
            owner_key = auth.resolve_whatsapp_owner(sender)
            if not owner_key:
                rep = f"Your WhatsApp isn't linked to Mnfz yet. Visit {_PUBLIC_BASE_URL} and tap Connect WhatsApp to link in one step."
            else:
                rep = _handle_whatsapp_message(owner_key, body_txt).get("reply", "")
        replies.append((sender, rep))
        if not is_twilio and rep:
            _send_meta_whatsapp_reply(sender, rep)

    if is_twilio:
        from xml.sax.saxutils import escape as xml_escape
        msg_xml = xml_escape(replies[0][1]) if replies else ""
        twiml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{msg_xml}</Message></Response>' if msg_xml else '<?xml version="1.0" encoding="UTF-8"?><Response/>'
        return Response(content=twiml, media_type="application/xml")
    return {"ok": True, "processed": len(replies), "replies": [r for _, r in replies]}


# ── Universal 1-Link Agent Gateway & Remote MCP Server (/mcp & /mcp/{token}) ──

_MCP_SECURITY_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}

_MCP_TOOLS = [
    {
        "name": "mnfz_list_workspaces",
        "description": "List all of the user's Mnfz Agent Workspaces (Spaces) and known PDFs with document and note counts.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "mnfz_get_workspace",
        "description": "Get all attached PDFs and all saved notes inside a specific Mnfz Workspace, including direct clickable page links.",
        "inputSchema": {
            "type": "object",
            "properties": {"space_id": {"type": "string", "description": "Workspace ID (e.g. sp_...)"}},
            "required": ["space_id"],
        },
    },
    {
        "name": "mnfz_search_knowledge",
        "description": "Search across all PDFs and notes in Mnfz (or inside one workspace) and return matching excerpts with direct Mnfz page links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search keywords or phrase (English or Arabic)"},
                "space_id": {"type": "string", "description": "Optional workspace ID to scope the search"},
                "limit": {"type": "integer", "description": "Max results (default 10, max 25)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "mnfz_read_pdf_pages",
        "description": "Read extracted text from specific pages (1-15 pages per call) of a PDF stored in Mnfz.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Document ID"},
                "start_page": {"type": "integer", "description": "First page number (1-indexed)", "default": 1},
                "end_page": {"type": "integer", "description": "Last page number (1-indexed)", "default": 5},
            },
            "required": ["doc_id"],
        },
    },
    {
        "name": "mnfz_get_chapters",
        "description": "Get the extracted Table of Contents / chapter-to-page map for a PDF in Mnfz.",
        "inputSchema": {
            "type": "object",
            "properties": {"doc_id": {"type": "string", "description": "Document ID"}},
            "required": ["doc_id"],
        },
    },
    {
        "name": "mnfz_pin_note",
        "description": "Pin a sticky note directly onto a PDF page or chapter (auto-resolves English & Arabic chapter names like 'Chapter 6' or 'الفصل السادس') so it appears on the user's PDF margin in Mnfz. Returns a direct clickable link.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Document ID (if omitted, uses the user's most recent document)"},
                "space_id": {"type": "string", "description": "Optional Workspace ID"},
                "page": {"type": "integer", "description": "Explicit page number (optional if chapter_hint is provided)"},
                "chapter_hint": {"type": "string", "description": "Chapter or section title/number (e.g. 'Chapter 6', '7.3 Answers', 'الفصل السادس')"},
                "text": {"type": "string", "description": "Note body to save onto the PDF margin"},
                "quote": {"type": "string", "description": "Optional short excerpt quote from the PDF"},
                "tag": {"type": "string", "description": "Optional lens tag: claim, evidence, critique, question, method"},
                "agent_name": {"type": "string", "description": "Name of the collaborating client or agent"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "mnfz_list_notes",
        "description": "List saved notes across Mnfz, optionally filtered by doc_id or space_id, with clickable page links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "space_id": {"type": "string"},
            },
        },
    },
    {
        "name": "mnfz_get_ontology",
        "description": "Get the compact Mnfz bridging ontology (~150 tokens): allowed entity types, allowed relation types, user custom types, and provenance governance rules. Call this once before writing to the Knowledge Graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "space_id": {"type": "string", "description": "Optional workspace ID to include workspace-specific custom ontology rules"},
            },
        },
    },
    {
        "name": "mnfz_kg_upsert_entity",
        "description": "Add or enrich a canonical entity in Mnfz's shared Knowledge Graph (validated against the ontology, with automatic alias deduplication so collaborating agents enrich the same node instead of duplicating).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Canonical entity name (e.g. 'ORAFT', 'Bridging Ontology')"},
                "entity_type": {"type": "string", "description": "Valid ontology entity type (e.g. Concept, Claim, Evidence, Method, Question, Document, Note, or custom)"},
                "summary": {"type": "string", "description": "Concise 1-2 sentence synthesis"},
                "aliases": {"type": "array", "items": {"type": "string"}, "description": "Alternative names/acronyms for cross-agent deduplication"},
                "space_id": {"type": "string"},
                "doc_id": {"type": "string", "description": "Source PDF doc_id for provenance"},
                "page": {"type": "integer", "description": "Source PDF page number"},
                "quote": {"type": "string", "description": "Optional short grounding quote"},
                "source_agent": {"type": "string", "description": "Collaborating client or agent name"},
                "confidence": {"type": "number", "description": "0.0 to 1.0"},
            },
            "required": ["name", "entity_type"],
        },
    },
    {
        "name": "mnfz_kg_add_relation",
        "description": "Connect two entities in Mnfz's Knowledge Graph with an ontology-validated directed edge (e.g. SUPPORTS, CONTRADICTS, DEFINES, CRITIQUES) plus PDF page provenance. Accepts entity IDs or names (auto-resolves aliases).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_entity": {"type": "string", "description": "Source entity ID (kge_...) or canonical name"},
                "relation_type": {"type": "string", "description": "Valid ontology relation (DEFINES, SUPPORTS, CONTRADICTS, EXTENDS, USES_METHOD, ANSWERS, CRITIQUES, MENTIONED_IN, or custom)"},
                "to_entity": {"type": "string", "description": "Target entity ID (kge_...) or canonical name"},
                "from_type": {"type": "string", "description": "Entity type if from_entity needs to be created (default Concept)"},
                "to_type": {"type": "string", "description": "Entity type if to_entity needs to be created (default Concept)"},
                "evidence_text": {"type": "string", "description": "Short rationale/evidence for this edge"},
                "space_id": {"type": "string"},
                "doc_id": {"type": "string"},
                "page": {"type": "integer"},
                "quote": {"type": "string"},
                "source_agent": {"type": "string"},
                "confidence": {"type": "number"},
            },
            "required": ["from_entity", "relation_type", "to_entity"],
        },
    },
    {
        "name": "mnfz_kg_query",
        "description": "Query a compact, token-saving 1-2 hop Knowledge Graph subgraph around a concept, entity, or document. Use this BEFORE reading full PDF pages to save tokens and see what other agents have already contributed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Concept, term, or question keywords"},
                "space_id": {"type": "string"},
                "doc_id": {"type": "string"},
                "entity_id": {"type": "string"},
                "hops": {"type": "integer", "default": 2},
                "limit": {"type": "integer", "default": 30},
            },
        },
    },
]


def _mcp_abs(deep_link: str) -> str:
    if not deep_link:
        return ""
    return deep_link if deep_link.startswith("http") else f"{_PUBLIC_BASE_URL}{deep_link}"


def _mcp_resolve_owner(path_token: str, request: Request, authorization: str | None) -> str:
    cand = (path_token or "").strip()
    if not cand and authorization and authorization.startswith("Bearer "):
        cand = authorization[7:].strip()
    if not cand:
        cand = (request.headers.get("x-mnfz-token") or "").strip()
    owner = auth.resolve_agent_token_owner(cand)
    if not owner:
        origin = _mcp_public_origin(request)
        headers = {
            **_MCP_SECURITY_HEADERS,
            "WWW-Authenticate": f'Bearer realm="mnfz", resource_metadata="{origin}/.well-known/oauth-protected-resource"',
        }
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Connect via MCP OAuth 2.1 at https://mnfz.tech/mcp.",
            headers=headers,
        )
    return owner


def _mcp_execute_tool(owner: str, name: str, args: dict) -> dict:
    args = args or {}
    if name == "mnfz_list_workspaces":
        spaces = auth.list_spaces(owner)
        docs = auth.list_owner_docs_summary(owner)
        return {"workspaces": spaces, "documents": docs}

    if name == "mnfz_get_workspace":
        sid = str(args.get("space_id") or "").strip()
        detail = auth.get_space_detail(owner, sid)
        if not detail:
            return {"error": f"Workspace '{sid}' not found"}
        for n in detail.get("notes") or []:
            n["url"] = _mcp_abs(n.get("deep_link", ""))
        return {"workspace": detail}

    if name == "mnfz_search_knowledge":
        q = str(args.get("query") or "").strip()
        sid = str(args.get("space_id") or "").strip()
        lim = int(args.get("limit") or 10)
        hits = auth.search_all_knowledge(owner, q, space_id=sid, limit=lim)
        for h in hits:
            h["url"] = _mcp_abs(h.get("deep_link", ""))
        return {"query": q, "count": len(hits), "hits": hits}

    if name == "mnfz_read_pdf_pages":
        did = str(args.get("doc_id") or "").strip()
        sp = int(args.get("start_page") or 1)
        ep = int(args.get("end_page") or (sp + 4))
        pages = auth.get_doc_pages_text(owner, did, start_page=sp, end_page=ep)
        return {"doc_id": did, "pages": pages}

    if name == "mnfz_get_chapters":
        did = str(args.get("doc_id") or "").strip()
        return {"doc_id": did, "chapters": auth.get_doc_chapters(owner, did)}

    if name == "mnfz_pin_note":
        did = str(args.get("doc_id") or "").strip()
        sid = str(args.get("space_id") or "").strip()
        if not did:
            latest = auth.get_latest_owner_doc(owner) or {}
            did = latest.get("doc_id") or "general_knowledge"
            if not sid:
                sid = latest.get("space_id") or ""
        text = str(args.get("text") or "").strip()
        if not text:
            return {"error": "text is required"}
        agent_name = str(args.get("agent_name") or "").strip()
        body_text = f"[{agent_name}] {text}" if (agent_name and not text.startswith(f"[{agent_name}]")) else text
        page = args.get("page")
        note, resolved_ch = auth.upsert_anchored_note(
            owner_key=owner,
            doc_id=did,
            page=int(page) if page is not None and str(page).strip() != "" else None,
            chapter_hint=str(args.get("chapter_hint") or "").strip(),
            text=body_text,
            quote=str(args.get("quote") or "").strip(),
            tag=str(args.get("tag") or "").strip(),
            source="agent",
            space_id=sid,
        )
        note["url"] = _mcp_abs(note.get("deep_link", ""))
        return {"ok": True, "note": note, "resolved_chapter": resolved_ch, "url": note["url"]}

    if name == "mnfz_list_notes":
        did = str(args.get("doc_id") or "").strip()
        sid = str(args.get("space_id") or "").strip()
        notes = auth.list_anchored_notes(owner, doc_id=did, space_id=sid)
        for n in notes:
            n["url"] = _mcp_abs(n.get("deep_link", ""))
        return {"count": len(notes), "notes": notes}

    if name == "mnfz_get_ontology":
        sid = str(args.get("space_id") or "").strip()
        return {"ontology": auth.get_kg_ontology(owner, space_id=sid)}

    if name == "mnfz_kg_upsert_entity":
        try:
            ent, merged = auth.upsert_kg_entity(
                owner_key=owner,
                name=str(args.get("name") or ""),
                entity_type=str(args.get("entity_type") or "Concept"),
                summary=str(args.get("summary") or ""),
                aliases=args.get("aliases") if isinstance(args.get("aliases"), list) else [],
                space_id=str(args.get("space_id") or ""),
                doc_id=str(args.get("doc_id") or ""),
                page=args.get("page"),
                quote=str(args.get("quote") or ""),
                source_agent=str(args.get("source_agent") or "agent"),
                confidence=float(args.get("confidence") if args.get("confidence") is not None else 0.9),
            )
            ent["url"] = _mcp_abs(ent.get("deep_link", ""))
            return {"ok": True, "merged_existing": merged, "entity": ent, "url": ent["url"]}
        except ValueError as ve:
            return {"error": str(ve)}

    if name == "mnfz_kg_add_relation":
        try:
            edge = auth.add_kg_edge(
                owner_key=owner,
                from_entity=str(args.get("from_entity") or ""),
                relation_type=str(args.get("relation_type") or ""),
                to_entity=str(args.get("to_entity") or ""),
                evidence_text=str(args.get("evidence_text") or ""),
                space_id=str(args.get("space_id") or ""),
                doc_id=str(args.get("doc_id") or ""),
                page=args.get("page"),
                quote=str(args.get("quote") or ""),
                source_agent=str(args.get("source_agent") or "agent"),
                confidence=float(args.get("confidence") if args.get("confidence") is not None else 0.9),
                from_type=str(args.get("from_type") or "Concept"),
                to_type=str(args.get("to_type") or "Concept"),
            )
            edge["url"] = _mcp_abs(edge.get("deep_link", ""))
            return {"ok": True, "edge": edge, "url": edge["url"]}
        except ValueError as ve:
            return {"error": str(ve)}

    if name == "mnfz_kg_query":
        sub = auth.query_kg_subgraph(
            owner_key=owner,
            query=str(args.get("query") or ""),
            space_id=str(args.get("space_id") or ""),
            doc_id=str(args.get("doc_id") or ""),
            entity_id=str(args.get("entity_id") or ""),
            hops=int(args.get("hops") or 2),
            limit=int(args.get("limit") or 30),
        )
        for ent in sub.get("entities") or []:
            ent["url"] = _mcp_abs(ent.get("deep_link", ""))
        for ed in sub.get("edges") or []:
            ed["url"] = _mcp_abs(ed.get("deep_link", ""))
        return sub

    raise KeyError(f"Unknown tool: {name}")


def _mcp_handle_rpc_item(owner: str, msg: dict) -> dict | None:
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    method = msg.get("method", "")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # JSON-RPC notification (no id) -> no response body needed
    if msg_id is None and method.startswith("notifications/"):
        return None

    if method == "initialize":
        proto = str(params.get("protocolVersion") or "2025-03-26")
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False}},
                "serverInfo": {"name": "mnfz-agent-gateway", "version": "1.0.0"},
                "instructions": (
                    "Mnfz Agent Gateway: use the shared ontology-governed Knowledge Graph as the token-saving source of truth! "
                    "Call mnfz_get_ontology once to see valid types/relations, call mnfz_kg_query before reading full PDF pages to see what other agents already know, "
                    "write grounded facts with mnfz_kg_upsert_entity / mnfz_kg_add_relation (always include doc_id + page + source_agent), "
                    "and pin margin notes with mnfz_pin_note. Always share the returned clickable Mnfz page URL."
                ),
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _MCP_TOOLS}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        try:
            res = _mcp_execute_tool(owner, tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}],
                    "structuredContent": res,
                    "isError": bool(res.get("error")),
                },
            }
        except KeyError:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Unknown tool: {tname}"}}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
            }
    if method == "resources/list":
        spaces = auth.list_spaces(owner)
        resources = [
            {
                "uri": "mnfz://knowledge/ontology",
                "name": "Mnfz Bridging Ontology",
                "description": "Allowed entity types, relation types, custom domain rules, and governance rules.",
                "mimeType": "application/json",
            },
            {
                "uri": "mnfz://knowledge/graph",
                "name": "Mnfz Knowledge Graph",
                "description": "Compact shared Knowledge Graph (entities, edges, provenance) across collaborating agents.",
                "mimeType": "application/json",
            },
            {
                "uri": "mnfz://knowledge/summary",
                "name": "Mnfz Knowledge Summary",
                "description": "Overview of all Workspaces, PDFs, and recent notes in Mnfz.",
                "mimeType": "application/json",
            },
        ]
        for sp in spaces:
            resources.append({
                "uri": f"mnfz://workspaces/{sp['id']}",
                "name": f"Workspace: {sp['name']}",
                "description": sp.get("description") or f"{sp.get('doc_count', 0)} docs, {sp.get('note_count', 0)} notes",
                "mimeType": "application/json",
            })
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"resources": resources}}
    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri == "mnfz://knowledge/ontology":
            payload = auth.get_kg_ontology(owner)
        elif uri == "mnfz://knowledge/graph":
            payload = auth.query_kg_subgraph(owner, limit=50)
        elif uri == "mnfz://knowledge/summary":
            payload = {
                "workspaces": auth.list_spaces(owner),
                "documents": auth.list_owner_docs_summary(owner),
                "recent_notes": auth.list_anchored_notes(owner)[:25],
            }
        elif uri.startswith("mnfz://workspaces/"):
            sid = uri.removeprefix("mnfz://workspaces/").strip()
            payload = auth.get_space_detail(owner, sid) or {"error": "Workspace not found"}
        else:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32002, "message": f"Unknown resource: {uri}"}}
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]
            },
        }
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def _mcp_gateway_manifest_md(owner: str, gateway_url: str) -> str:
    spaces = auth.list_spaces(owner)
    docs = auth.list_owner_docs_summary(owner)
    notes = auth.list_anchored_notes(owner)[:15]
    lines = [
        "# Mnfz Agent Knowledge Gateway (MCP)",
        "",
        "This gateway connects any AI assistant or MCP client to the user's **Mnfz** PDF library, margin notes, and **Mnjm** knowledge graph.",
        "",
        f"- **MCP Endpoint (Streamable HTTP / JSON-RPC 2.0):** `POST {gateway_url}`",
        f"- **Tools:** `mnfz_list_workspaces`, `mnfz_get_workspace`, `mnfz_search_knowledge`, `mnfz_read_pdf_pages`, `mnfz_get_chapters`, `mnfz_pin_note`, `mnfz_list_notes`",
        "",
        f"## Workspaces ({len(spaces)})",
    ]
    if spaces:
        for sp in spaces:
            lines.append(f"- **{sp['name']}** (`{sp['id']}`) — {sp.get('doc_count', 0)} docs, {sp.get('note_count', 0)} notes")
    else:
        lines.append("- _(No workspaces created yet)_")
    lines.append("")
    lines.append(f"## Documents ({len(docs)})")
    if docs:
        for d in docs[:20]:
            lines.append(f"- **{d.get('filename') or d['doc_id']}** (`doc_id: {d['doc_id']}`, {d.get('total_pages', 0)} pages)")
    else:
        lines.append("- _(No PDFs synced yet)_")
    lines.append("")
    lines.append(f"## Recent Notes ({len(notes)})")
    if notes:
        for n in notes:
            url = _mcp_abs(n.get("deep_link", ""))
            ch = f" ({n['chapter_hint']})" if n.get("chapter_hint") else ""
            lines.append(f"- **Page {n['page']}{ch}:** {n['text'][:200]} — [Open in Mnfz]({url})")
    else:
        lines.append("- _(No notes saved yet)_")
    lines.extend([
        "",
        "## Quick Pin-a-Note Example (JSON-RPC 2.0)",
        "```json",
        json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "mnfz_pin_note",
                "arguments": {
                    "chapter_hint": "Chapter 6",
                    "text": "Key takeaway shared from collaborating agent.",
                    "agent_name": "My Assistant",
                },
            },
        }, indent=2),
        "```",
    ])
    return "\n".join(lines)


def _mcp_public_origin(request: Request) -> str:
    host = (request.url.hostname or "").lower()
    if host in ("localhost", "127.0.0.1"):
        return str(request.base_url).rstrip("/")
    return _PUBLIC_BASE_URL


@app.post("/api/agent/gateway-link")
async def api_create_gateway_link(request: Request, regenerate: bool = False, authorization: str | None = Header(None)):
    """Create or regenerate a single personal copy-pasteable MCP Gateway Link for any external agent."""
    owner, minted = _workspace_owner(request, authorization, mint=True)
    if regenerate:
        for t in auth.list_agent_tokens(owner):
            if t.get("label") == "Agent Gateway Link":
                auth.revoke_agent_token(owner, t["id"])
    tok = auth.create_agent_token(owner, label="Agent Gateway Link")
    origin = _mcp_public_origin(request)
    url = f"{origin}/mcp/{tok['token']}"
    payload = {
        "ok": True,
        "id": tok["id"],
        "url": url,
        "mcp_base_url": f"{origin}/mcp",
        "token_prefix": tok["token_prefix"],
    }
    resp = _attach_sid_if_minted(payload, request, minted)
    for k, v in _MCP_SECURITY_HEADERS.items():
        resp.headers[k] = v
    return resp


@app.get("/.well-known/oauth-protected-resource")
@app.get("/.well-known/oauth-protected-resource/mcp")
async def oauth_protected_resource_metadata(request: Request):
    origin = _mcp_public_origin(request)
    return JSONResponse(
        {
            "resource": f"{origin}/mcp",
            "authorization_servers": [origin],
            "bearer_methods_supported": ["header"],
            "scopes_supported": ["mnfz:read", "mnfz:write"],
        },
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/.well-known/oauth-authorization-server")
@app.get("/.well-known/openid-configuration")
async def oauth_authorization_server_metadata(request: Request):
    origin = _mcp_public_origin(request)
    return JSONResponse(
        {
            "issuer": origin,
            "authorization_endpoint": f"{origin}/oauth/authorize",
            "token_endpoint": f"{origin}/oauth/token",
            "registration_endpoint": f"{origin}/oauth/register",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
            "scopes_supported": ["mnfz:read", "mnfz:write"],
        },
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.post("/oauth/register")
async def oauth_dynamic_client_register(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "invalid_client_metadata", "error_description": "Invalid JSON body."}, status_code=400)
    try:
        client = auth.register_oauth_client(
            client_name=str(body.get("client_name") or "AI Assistant"),
            redirect_uris=body.get("redirect_uris") if isinstance(body.get("redirect_uris"), list) else [],
            token_endpoint_auth_method=str(body.get("token_endpoint_auth_method") or "none"),
        )
        return JSONResponse(client, status_code=201, headers=_MCP_SECURITY_HEADERS)
    except ValueError as ve:
        return JSONResponse({"error": "invalid_client_metadata", "error_description": str(ve)}, status_code=400)


def _render_oauth_consent_html(
    client_name: str,
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    state: str,
    scope: str,
    csrf_token: str,
    owner_label: str,
    is_signed_in: bool,
) -> str:
    esc = _html.escape
    account_badge = (
        f'<div class="acct ok">Signed in as <strong>{esc(owner_label)}</strong></div>'
        if is_signed_in
        else '<div class="acct">Connecting your current <strong>Mnfz browser workspace</strong>. <a href="/" target="_blank" rel="noopener">Sign in with Google</a> first if you want your synced account.</div>'
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Connect {esc(client_name)} to Mnfz</title>
<style>
  :root{{--bg:#f6f8fc;--card:#fff;--ink:#1f1f1f;--sub:#5f6368;--pri:#0b57d0;--line:#e0e3eb;}}
  *{{box-sizing:border-box}}
  body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:var(--bg);color:var(--ink);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:20px}}
  .card{{width:100%;max-width:440px;background:var(--card);border:1px solid var(--line);border-radius:20px;padding:28px 26px;box-shadow:0 12px 34px rgba(15,23,42,.08)}}
  .head{{display:flex;align-items:center;gap:12px;margin-bottom:16px}}
  h1{{margin:0;font-size:20px;line-height:1.25}}
  .sub{{font-size:13.5px;color:var(--sub);margin:4px 0 0}}
  .perms{{margin:16px 0;padding:12px 14px;border-radius:12px;background:#f8fafd;border:1px solid var(--line);font-size:13px;line-height:1.6}}
  .perms ul{{margin:6px 0 0 18px;padding:0}}
  .acct{{font-size:12.5px;color:var(--sub);padding:10px 12px;border-radius:10px;background:#f3f6fc;margin-bottom:18px}}
  .acct.ok{{background:#eef7f0;color:#14532d}}
  .acct a{{color:var(--pri);font-weight:600}}
  .actions{{display:flex;gap:10px;justify-content:flex-end}}
  button{{border:0;border-radius:999px;padding:10px 20px;font:inherit;font-size:13.5px;font-weight:600;cursor:pointer}}
  .deny{{background:#eef1f6;color:var(--ink)}}
  .allow{{background:var(--pri);color:#fff}}
  .foot{{margin-top:14px;font-size:11.5px;color:var(--sub);text-align:center}}
</style>
</head>
<body>
  <div class="card">
    <div class="head">
      <svg width="40" height="42" viewBox="0 0 54 52" aria-hidden="true">
        <g transform="translate(12.0, 1.2) rotate(45 24 14)">
          <path d="M 11.5 6.8 Q 24 1.5 36.5 6.8" fill="none" stroke="#1a73e8" stroke-width="2.3" stroke-linecap="round"/>
          <path d="M 14.5 11.2 Q 24 6.8 33.5 11.2" fill="none" stroke="#1a73e8" stroke-width="2.4" stroke-linecap="round"/>
          <path d="M 17.5 15.6 Q 24 12.2 30.5 15.6" fill="none" stroke="#1a73e8" stroke-width="2.5" stroke-linecap="round"/>
        </g>
        <line x1="19.5" y1="26" x2="14.5" y2="20" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/><circle cx="14.2" cy="19.4" r="2.3" fill="#1a73e8"/>
        <line x1="28.5" y1="26" x2="33.5" y2="18.2" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/><circle cx="33.8" cy="17.6" r="2.4" fill="#1a73e8"/>
        <rect x="8.5" y="25.5" width="31" height="22.5" rx="6.5" fill="#f3f7ff" stroke="#1b2640" stroke-width="2.4"/>
        <circle cx="18.2" cy="34.2" r="2.1" fill="#1b2640"/><circle cx="29.8" cy="34.2" r="2.1" fill="#1b2640"/>
        <path d="M 16.4 39.2 Q 24 45.2 31.6 39.2" fill="none" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/>
      </svg>
      <div>
        <h1>Connect {esc(client_name)} to Mnfz</h1>
        <p class="sub">One-click private connection — no secret keys pasted in chat.</p>
      </div>
    </div>
    {account_badge}
    <div class="perms">
      <strong>{esc(client_name)}</strong> will be able to:
      <ul>
        <li>Read and search your Mnfz PDFs &amp; chapters</li>
        <li>Pin sticky notes directly onto your PDF pages</li>
        <li>Read and add structured ideas in <strong>Mnjm</strong></li>
      </ul>
    </div>
    <form method="post" action="/oauth/authorize/decision">
      <input type="hidden" name="csrf" value="{esc(csrf_token)}" />
      <input type="hidden" name="client_id" value="{esc(client_id)}" />
      <input type="hidden" name="redirect_uri" value="{esc(redirect_uri)}" />
      <input type="hidden" name="code_challenge" value="{esc(code_challenge)}" />
      <input type="hidden" name="state" value="{esc(state)}" />
      <input type="hidden" name="scope" value="{esc(scope)}" />
      <div class="actions">
        <button type="submit" name="decision" value="deny" class="deny">Cancel</button>
        <button type="submit" name="decision" value="allow" class="allow">Allow</button>
      </div>
    </form>
    <div class="foot">You can disconnect {esc(client_name)} anytime from Mnfz → Connect Agents.</div>
  </div>
</body>
</html>"""


@app.get("/oauth/authorize", response_class=HTMLResponse)
async def oauth_authorize_get(
    request: Request,
    response_type: str = "",
    client_id: str = "",
    redirect_uri: str = "",
    code_challenge: str = "",
    code_challenge_method: str = "S256",
    state: str = "",
    scope: str = "mnfz:read mnfz:write",
):
    if response_type != "code":
        raise HTTPException(status_code=400, detail="Unsupported response_type; expected 'code'.")
    client = auth.get_oauth_client(client_id)
    if not client:
        raise HTTPException(status_code=400, detail="Unknown client_id.")
    if redirect_uri not in client["redirect_uris"]:
        raise HTTPException(status_code=400, detail="redirect_uri does not match registered client.")
    if not code_challenge or (code_challenge_method or "S256").upper() != "S256":
        raise HTTPException(status_code=400, detail="PKCE S256 code_challenge is required.")

    owner, minted = _workspace_owner(request, None, mint=True)
    is_signed_in = owner.startswith("u:")
    owner_label = owner
    if is_signed_in:
        u = auth.get_user_by_id(owner.removeprefix("u:"))
        if u:
            owner_label = u.get("email") or u.get("name") or owner
    csrf = secrets.token_urlsafe(24)
    html_page = _render_oauth_consent_html(
        client_name=client["client_name"],
        client_id=client_id,
        redirect_uri=redirect_uri,
        code_challenge=code_challenge,
        state=state,
        scope=scope or "mnfz:read mnfz:write",
        csrf_token=csrf,
        owner_label=owner_label,
        is_signed_in=is_signed_in,
    )
    resp = HTMLResponse(content=html_page, headers=_MCP_SECURITY_HEADERS)
    secure = request.url.scheme == "https" or (request.headers.get("x-forwarded-proto") or "").lower() == "https"
    resp.set_cookie("mnfz_oauth_csrf", csrf, httponly=True, samesite="lax", secure=secure, max_age=600)
    if minted:
        resp.set_cookie(_SID_COOKIE, minted, httponly=True, samesite="lax", secure=secure, max_age=60 * 60 * 24 * 180)
    return resp


@app.post("/oauth/authorize/decision")
async def oauth_authorize_decision(
    request: Request,
    csrf: str = Form(""),
    decision: str = Form("deny"),
    client_id: str = Form(""),
    redirect_uri: str = Form(""),
    code_challenge: str = Form(""),
    state: str = Form(""),
    scope: str = Form("mnfz:read mnfz:write"),
):
    cookie_csrf = request.cookies.get("mnfz_oauth_csrf") or ""
    if not csrf or not cookie_csrf or not secrets.compare_digest(csrf, cookie_csrf):
        raise HTTPException(status_code=403, detail="Invalid or expired authorization session. Please try connecting again.")
    client = auth.get_oauth_client(client_id)
    if not client or redirect_uri not in client["redirect_uris"]:
        raise HTTPException(status_code=400, detail="Invalid client or redirect_uri.")

    sep = "&" if "?" in redirect_uri else "?"
    if decision != "allow":
        params = {"error": "access_denied"}
        if state:
            params["state"] = state
        return RedirectResponse(url=f"{redirect_uri}{sep}{urllib.parse.urlencode(params)}", status_code=302)

    owner, _ = _workspace_owner(request, None, mint=True)
    code = auth.create_oauth_code(
        client_id=client_id,
        owner_key=owner,
        redirect_uri=redirect_uri,
        code_challenge=code_challenge,
        scope=scope or "mnfz:read mnfz:write",
    )
    params = {"code": code}
    if state:
        params["state"] = state
    resp = RedirectResponse(url=f"{redirect_uri}{sep}{urllib.parse.urlencode(params)}", status_code=302)
    resp.delete_cookie("mnfz_oauth_csrf")
    return resp


@app.post("/oauth/token")
async def oauth_token_exchange(request: Request):
    ctype = (request.headers.get("content-type") or "").lower()
    if "application/json" in ctype:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        form = await request.form()
        data = dict(form)
    grant_type = str(data.get("grant_type") or "")
    if grant_type != "authorization_code":
        return JSONResponse(
            {"error": "unsupported_grant_type", "error_description": "Only authorization_code is supported."},
            status_code=400,
            headers=_MCP_SECURITY_HEADERS,
        )
    try:
        tok = auth.consume_oauth_code(
            code=str(data.get("code") or ""),
            client_id=str(data.get("client_id") or ""),
            redirect_uri=str(data.get("redirect_uri") or ""),
            code_verifier=str(data.get("code_verifier") or ""),
        )
        return JSONResponse(tok, headers=_MCP_SECURITY_HEADERS)
    except ValueError as ve:
        return JSONResponse({"error": "invalid_grant", "error_description": str(ve)}, status_code=400, headers=_MCP_SECURITY_HEADERS)


def _agent_onboarding_prompt_md(origin: str) -> str:
    return "\n".join([
        "# Mnfz & Mnjm — External Client Integration Reference",
        "",
        "Mnfz is a **PDF reading library and agent harness** designed to help AI agents help users read deeply, understand books and papers, anchor notes to exact PDF pages, and collaborate through **Mnjm** (a user-owned, ontology-governed Knowledge Graph).",
        "Any external AI assistant, MCP client, or HTTP tool can connect to a user's workspace using **MCP OAuth 2.1**, **Device Pairing**, or the **web workspace** — without ever pasting a secret token into chat.",
        "",
        "---",
        "",
        "## 1. Standard MCP Connection (OAuth 2.1 + PKCE)",
        "",
        f"- **MCP Streamable HTTP Endpoint:** `{origin}/mcp`",
        f"- **Protected Resource Metadata (RFC 9728):** `{origin}/.well-known/oauth-protected-resource`",
        f"- **Authorization Server Metadata (RFC 8414):** `{origin}/.well-known/oauth-authorization-server`",
        f"- **Dynamic Client Registration (RFC 7591):** `POST {origin}/oauth/register`",
        "",
        "Unauthenticated `POST /mcp` requests return `401` with a standard `WWW-Authenticate: Bearer resource_metadata=...` header so any OAuth-capable MCP client can complete 1-click user approval automatically.",
        "",
        "---",
        "",
        "## 2. Device Pairing API (for HTTP Clients Without Built-in MCP OAuth)",
        "",
        "When a user explicitly asks a client to pair with Mnfz via HTTP:",
        "",
        "1. **Start pairing:**",
        "   ```http",
        f"   POST {origin}/api/agent/pair/start",
        "   Content-Type: application/json",
        "",
        '   {"agent_name": "<client name>"}',
        "   ```",
        "   Returns `verification_url` (e.g. `https://mnfz.tech/pair/MNFZ-7K4P`), `user_code`, and a private `device_code` (kept local by the client, never shared in chat).",
        "",
        "2. **User approval:**",
        "   The user opens `verification_url` in their browser and clicks **Allow**.",
        "",
        "3. **Retrieve Bearer token:**",
        "   ```http",
        f"   POST {origin}/api/agent/pair/poll",
        "   Content-Type: application/json",
        "",
        '   {"device_code": "<device_code>"}',
        "   ```",
        "   Returns `202` (`authorization_pending`) until approved, then `200` once with `{\"status\": \"approved\", \"access_token\": \"...\", \"token_type\": \"Bearer\"}`.",
        "",
        "---",
        "",
        "## 3. Authenticated Capabilities (`Authorization: Bearer <token>`)",
        "",
        f"### MCP JSON-RPC 2.0 (`POST {origin}/mcp`)",
        "- `mnfz_get_ontology` — Fetch allowed Mnjm entity types, relation types, and user rules.",
        "- `mnfz_kg_query` — Query a compact 1–2 hop subgraph in Mnjm (reduces token usage vs. reading full PDFs).",
        "- `mnfz_kg_upsert_entity` — Add or enrich a canonical entity in Mnjm (deduplicates aliases; supports `doc_id`, `page`, `source_agent`).",
        "- `mnfz_kg_add_relation` — Link two entities using an ontology-approved relation.",
        "- `mnfz_list_workspaces` / `mnfz_get_workspace` — List reading workspaces, PDFs, and notes.",
        "- `mnfz_search_knowledge` / `mnfz_read_pdf_pages` / `mnfz_get_chapters` — Search and read specific PDF pages.",
        "- `mnfz_pin_note` / `mnfz_list_notes` — Anchor a sticky note onto a specific PDF chapter or page.",
        "",
        "### Equivalent REST Endpoints",
        f"- `GET {origin}/api/kg/ontology` — Active Mnjm ontology & rules",
        f"- `GET {origin}/api/kg/graph?q=<topic>&hops=2` — Compact Mnjm subgraph",
        f"- `POST {origin}/api/kg/entities` — Add or merge an entity",
        f"- `POST {origin}/api/kg/edges` — Connect two entities",
        f"- `GET {origin}/api/spaces` / `POST {origin}/api/notes` — Workspaces and anchored PDF notes",
        "",
        "---",
        "",
        "## 4. Direct Web Workspace & WebMCP (for Browser-Only Assistants)",
        "",
        f"Assistants that cannot add custom MCP servers or send raw HTTP POST requests can work directly with the user inside the web workspace:",
        f"- **Main Mnfz Reader & Agent:** `{origin}/`",
        f"- **Standalone Mnjm Knowledge Space (zero-modal, semantic forms):** `{origin}/mnjm`",
        "Both pages also expose browser-native **WebMCP** tools (`navigator.modelContext`) when supported by the user's browser.",
    ])


@app.get("/connect")
async def agent_connect_onboarding(request: Request):
    """Public, zero-secret agent onboarding prompt & pairing instructions."""
    origin = _mcp_public_origin(request)
    md = _agent_onboarding_prompt_md(origin)
    return Response(content=md, media_type="text/markdown; charset=utf-8", headers={"Cache-Control": "no-cache"})


class AgentPairStartRequest(BaseModel):
    agent_name: str = "AI Agent"


class AgentPairPollRequest(BaseModel):
    device_code: str = ""


@app.post("/api/agent/pair/start")
async def api_agent_pair_start(req: AgentPairStartRequest, request: Request):
    origin = _mcp_public_origin(request)
    info = auth.start_agent_pairing(agent_name=req.agent_name)
    return JSONResponse(
        {
            "ok": True,
            "device_code": info["device_code"],
            "user_code": info["user_code"],
            "agent_name": info["agent_name"],
            "verification_url": f"{origin}/pair/{info['user_code']}",
            "poll_url": f"{origin}/api/agent/pair/poll",
            "expires_in": info["expires_in"],
            "interval": info["interval"],
        },
        headers=_MCP_SECURITY_HEADERS,
    )


@app.post("/api/agent/pair/poll")
async def api_agent_pair_poll(req: AgentPairPollRequest, request: Request):
    origin = _mcp_public_origin(request)
    res = auth.poll_agent_pairing(req.device_code)
    if res["status"] == "approved":
        res["mcp_url"] = f"{origin}/mcp"
        res["rest_base"] = origin
        return JSONResponse(res, status_code=200, headers=_MCP_SECURITY_HEADERS)
    if res["status"] == "authorization_pending":
        return JSONResponse(res, status_code=202, headers=_MCP_SECURITY_HEADERS)
    return JSONResponse(res, status_code=400, headers=_MCP_SECURITY_HEADERS)


def _render_pair_page_html(
    *,
    pairing: dict | None,
    user_code: str,
    csrf_token: str,
    owner_label: str,
    is_signed_in: bool,
    done_state: str = "",
) -> str:
    esc = _html.escape
    bot_svg = """<svg width="42" height="44" viewBox="0 0 54 52" aria-hidden="true">
        <g transform="translate(12.0, 1.2) rotate(45 24 14)">
          <path d="M 11.5 6.8 Q 24 1.5 36.5 6.8" fill="none" stroke="#1a73e8" stroke-width="2.3" stroke-linecap="round"/>
          <path d="M 14.5 11.2 Q 24 6.8 33.5 11.2" fill="none" stroke="#1a73e8" stroke-width="2.4" stroke-linecap="round"/>
          <path d="M 17.5 15.6 Q 24 12.2 30.5 15.6" fill="none" stroke="#1a73e8" stroke-width="2.5" stroke-linecap="round"/>
        </g>
        <line x1="19.5" y1="26" x2="14.5" y2="20" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/><circle cx="14.2" cy="19.4" r="2.3" fill="#1a73e8"/>
        <line x1="28.5" y1="26" x2="33.5" y2="18.2" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/><circle cx="33.8" cy="17.6" r="2.4" fill="#1a73e8"/>
        <rect x="8.5" y="25.5" width="31" height="22.5" rx="6.5" fill="#f3f7ff" stroke="#1b2640" stroke-width="2.4"/>
        <circle cx="18.2" cy="34.2" r="2.1" fill="#1b2640"/><circle cx="29.8" cy="34.2" r="2.1" fill="#1b2640"/>
        <path d="M 16.4 39.2 Q 24 45.2 31.6 39.2" fill="none" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/>
      </svg>"""
    if done_state == "approved":
        agent_n = esc((pairing or {}).get("agent_name") or "Your AI Agent")
        body_html = f"""
        <div class="head">{bot_svg}<div><h1>Connected to {agent_n}!</h1><p class="sub">You can return to your agent chat now — it can collaborate with Mnfz &amp; Mnjm automatically.</p></div></div>
        <div class="acct ok">Approved for <strong>{esc(owner_label if is_signed_in else 'your Mnfz workspace')}</strong>. You can revoke access anytime under <strong>Mnfz → Connect Agents</strong>.</div>
        <div class="actions"><a href="/" class="btn allow" style="text-decoration:none">Open Mnfz</a></div>"""
    elif done_state == "denied":
        body_html = f"""
        <div class="head">{bot_svg}<div><h1>Connection Cancelled</h1><p class="sub">No access was granted.</p></div></div>
        <div class="actions"><a href="/" class="btn deny" style="text-decoration:none">Back to Mnfz</a></div>"""
    elif not pairing:
        body_html = f"""
        <div class="head">{bot_svg}<div><h1>Pair an AI Agent with Mnfz</h1><p class="sub">Enter the short code your agent gave you (e.g. MNFZ-7K4P).</p></div></div>
        {'<div class="acct err">That code was not found or has expired (codes last 10 minutes). Ask your agent for a fresh link.</div>' if user_code else ''}
        <form method="get" action="/pair" style="display:flex;gap:8px;margin-top:14px">
          <input name="code" value="{esc(user_code)}" placeholder="MNFZ-7K4P" required style="flex:1;padding:10px 12px;border-radius:10px;border:1.5px solid #cbd5e1;font:inherit;font-size:15px;letter-spacing:.06em;text-transform:uppercase" />
          <button type="submit" class="btn allow">Continue</button>
        </form>"""
    else:
        agent_n = esc(pairing["agent_name"])
        code_s = esc(pairing["user_code"])
        acct_html = (
            f'<div class="acct ok">Signed in as <strong>{esc(owner_label)}</strong></div>'
            if is_signed_in
            else '<div class="acct">Connecting your current <strong>Mnfz browser workspace</strong>. <a href="/" target="_blank" rel="noopener">Sign in with Google</a> first if you want your synced account.</div>'
        )
        body_html = f"""
        <div class="head">{bot_svg}<div><h1>Allow {agent_n}?</h1><p class="sub">Verify the code matches what your agent showed you.</p></div></div>
        <div class="code-box">{code_s}</div>
        {acct_html}
        <div class="perms">
          <strong>{agent_n}</strong> will be able to:
          <ul>
            <li>Read and search your Mnfz PDFs &amp; chapters</li>
            <li>Pin sticky notes directly onto your PDF pages</li>
            <li>Read and add structured ideas in <strong>Mnjm</strong></li>
          </ul>
        </div>
        <form method="post" action="/pair/decision">
          <input type="hidden" name="csrf" value="{esc(csrf_token)}" />
          <input type="hidden" name="user_code" value="{code_s}" />
          <div class="actions">
            <button type="submit" name="decision" value="deny" class="btn deny">Cancel</button>
            <button type="submit" name="decision" value="allow" class="btn allow">Allow</button>
          </div>
        </form>
        <div class="foot">Zero secret keys are pasted in chat. Disconnect anytime in Mnfz → Connect Agents.</div>"""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Pair Agent with Mnfz</title>
<style>
  :root{{--bg:#f6f8fc;--card:#fff;--ink:#1f1f1f;--sub:#5f6368;--pri:#0b57d0;--line:#e0e3eb;}}
  *{{box-sizing:border-box}}
  body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:var(--bg);color:var(--ink);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:20px}}
  .card{{width:100%;max-width:440px;background:var(--card);border:1px solid var(--line);border-radius:20px;padding:28px 26px;box-shadow:0 12px 34px rgba(15,23,42,.08)}}
  .head{{display:flex;align-items:center;gap:12px;margin-bottom:14px}}
  h1{{margin:0;font-size:20px;line-height:1.25}}
  .sub{{font-size:13.5px;color:var(--sub);margin:4px 0 0}}
  .code-box{{text-align:center;font-size:26px;font-weight:800;letter-spacing:.12em;padding:12px;border-radius:14px;background:#eef3fd;color:#0b57d0;margin:14px 0}}
  .perms{{margin:14px 0 18px;padding:12px 14px;border-radius:12px;background:#f8fafd;border:1px solid var(--line);font-size:13px;line-height:1.6}}
  .perms ul{{margin:6px 0 0 18px;padding:0}}
  .acct{{font-size:12.5px;color:var(--sub);padding:10px 12px;border-radius:10px;background:#f3f6fc;margin-bottom:12px}}
  .acct.ok{{background:#eef7f0;color:#14532d}}
  .acct.err{{background:#fce8e6;color:#a50e0e}}
  .acct a{{color:var(--pri);font-weight:600}}
  .actions{{display:flex;gap:10px;justify-content:flex-end}}
  .btn{{border:0;border-radius:999px;padding:10px 20px;font:inherit;font-size:13.5px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center}}
  .deny{{background:#eef1f6;color:var(--ink)}}
  .allow{{background:var(--pri);color:#fff}}
  .foot{{margin-top:14px;font-size:11.5px;color:var(--sub);text-align:center}}
</style>
</head>
<body><div class="card">{body_html}</div></body>
</html>"""


@app.get("/pair", response_class=HTMLResponse)
@app.get("/pair/{user_code}", response_class=HTMLResponse)
async def pair_agent_get(request: Request, user_code: str = "", code: str = ""):
    target_code = (user_code or code or "").strip()
    pairing = auth.get_agent_pairing_by_user_code(target_code) if target_code else None
    if pairing and pairing["status"] != "pending":
        pairing = None
    owner, minted = _workspace_owner(request, None, mint=True)
    is_signed_in = owner.startswith("u:")
    owner_label = owner
    if is_signed_in:
        u = auth.get_user_by_id(owner.removeprefix("u:"))
        if u:
            owner_label = u.get("email") or u.get("name") or owner
    csrf = secrets.token_urlsafe(24)
    html_page = _render_pair_page_html(
        pairing=pairing,
        user_code=target_code,
        csrf_token=csrf,
        owner_label=owner_label,
        is_signed_in=is_signed_in,
    )
    resp = HTMLResponse(content=html_page, headers=_MCP_SECURITY_HEADERS)
    secure = request.url.scheme == "https" or (request.headers.get("x-forwarded-proto") or "").lower() == "https"
    resp.set_cookie("mnfz_pair_csrf", csrf, httponly=True, samesite="lax", secure=secure, max_age=600)
    if minted:
        resp.set_cookie(_SID_COOKIE, minted, httponly=True, samesite="lax", secure=secure, max_age=60 * 60 * 24 * 180)
    return resp


@app.post("/pair/decision", response_class=HTMLResponse)
async def pair_agent_decision(
    request: Request,
    csrf: str = Form(""),
    user_code: str = Form(""),
    decision: str = Form("deny"),
):
    cookie_csrf = request.cookies.get("mnfz_pair_csrf") or ""
    if not csrf or not cookie_csrf or not secrets.compare_digest(csrf, cookie_csrf):
        raise HTTPException(status_code=403, detail="Invalid or expired pairing session. Please reopen the link from your agent.")
    owner, _ = _workspace_owner(request, None, mint=True)
    is_signed_in = owner.startswith("u:")
    owner_label = owner
    if is_signed_in:
        u = auth.get_user_by_id(owner.removeprefix("u:"))
        if u:
            owner_label = u.get("email") or u.get("name") or owner
    allow = decision == "allow"
    decided = auth.decide_agent_pairing(user_code, owner, allow=allow)
    html_page = _render_pair_page_html(
        pairing=decided,
        user_code=user_code,
        csrf_token="",
        owner_label=owner_label,
        is_signed_in=is_signed_in,
        done_state=("approved" if (decided and allow) else ("denied" if decided else "")),
    )
    resp = HTMLResponse(content=html_page, headers=_MCP_SECURITY_HEADERS)
    resp.delete_cookie("mnfz_pair_csrf")
    return resp


@app.get("/mcp")
@app.get("/mcp/{path_token}")
async def mcp_gateway_get(request: Request, path_token: str = "", authorization: str | None = Header(None)):
    accept = (request.headers.get("accept") or "").lower()
    origin = _mcp_public_origin(request)
    # Public clean onboarding prompt on GET /mcp when unauthenticated by a human/agent reader (no token in URL!)
    if not path_token and not authorization and not request.headers.get("x-mnfz-token"):
        if "text/event-stream" in accept or ("application/json" in accept and "text/html" not in accept):
            raise HTTPException(
                status_code=401,
                detail="Authentication required. Connect via MCP OAuth 2.1.",
                headers={
                    **_MCP_SECURITY_HEADERS,
                    "WWW-Authenticate": f'Bearer realm="mnfz", resource_metadata="{origin}/.well-known/oauth-protected-resource"',
                },
            )
        return Response(content=_agent_onboarding_prompt_md(origin), media_type="text/markdown; charset=utf-8", headers={"Cache-Control": "public, max-age=120"})

    owner = _mcp_resolve_owner(path_token, request, authorization)
    if "text/event-stream" in accept and "text/html" not in accept:
        return Response(status_code=405, headers={**_MCP_SECURITY_HEADERS, "Allow": "POST, GET"})
    gateway_url = f"{origin}/mcp/{path_token}" if path_token else f"{origin}/mcp"
    if "application/json" in accept and "text/html" not in accept:
        return JSONResponse(
            {
                "name": "mnfz-agent-gateway",
                "protocol": "mcp-jsonrpc-2.0",
                "endpoint": gateway_url,
                "tools": _MCP_TOOLS,
                "workspaces": auth.list_spaces(owner),
                "documents": auth.list_owner_docs_summary(owner),
                "recent_notes": auth.list_anchored_notes(owner)[:20],
            },
            headers=_MCP_SECURITY_HEADERS,
        )
    md = _mcp_gateway_manifest_md(owner, gateway_url)
    return Response(content=md, media_type="text/markdown; charset=utf-8", headers=_MCP_SECURITY_HEADERS)


@app.post("/mcp")
@app.post("/mcp/{path_token}")
async def mcp_gateway_post(request: Request, path_token: str = "", authorization: str | None = Header(None)):
    owner = _mcp_resolve_owner(path_token, request, authorization)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
            status_code=400,
            headers=_MCP_SECURITY_HEADERS,
        )
    if isinstance(body, list):
        results = [r for item in body if (r := _mcp_handle_rpc_item(owner, item)) is not None]
        if not results:
            return Response(status_code=202, headers=_MCP_SECURITY_HEADERS)
        return JSONResponse(results, headers=_MCP_SECURITY_HEADERS)
    res = _mcp_handle_rpc_item(owner, body)
    if res is None:
        return Response(status_code=202, headers=_MCP_SECURITY_HEADERS)
    return JSONResponse(res, headers=_MCP_SECURITY_HEADERS)


# ── Knowledge Graph & Ontology REST API (UI + Direct Agent Collaboration) ────

class KgOntologySaveRequest(BaseModel):
    space_id: str = ""
    custom_entity_types: list[str] = []
    custom_relation_types: list[str] = []
    governance_note: str = ""


class KgEntityRequest(BaseModel):
    name: str
    entity_type: str = "Concept"
    summary: str = ""
    aliases: list[str] = []
    space_id: str = ""
    doc_id: str = ""
    page: int | None = None
    quote: str = ""
    source_agent: str = "user"
    confidence: float = 0.9


class KgEdgeRequest(BaseModel):
    from_entity: str
    relation_type: str
    to_entity: str
    from_type: str = "Concept"
    to_type: str = "Concept"
    evidence_text: str = ""
    space_id: str = ""
    doc_id: str = ""
    page: int | None = None
    quote: str = ""
    source_agent: str = "user"
    confidence: float = 0.9


class KgStatusPatchRequest(BaseModel):
    status: str


@app.get("/api/kg/ontology")
async def api_get_kg_ontology(request: Request, space_id: str = "", authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    return _attach_sid_if_minted({"ontology": auth.get_kg_ontology(owner, space_id=space_id)}, request, minted)


@app.put("/api/kg/ontology")
async def api_save_kg_ontology(req: KgOntologySaveRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ont = auth.save_kg_ontology(
        owner,
        space_id=req.space_id,
        custom_entity_types=req.custom_entity_types,
        custom_relation_types=req.custom_relation_types,
        governance_note=req.governance_note,
    )
    return _attach_sid_if_minted({"ok": True, "ontology": ont}, request, minted)


@app.get("/api/kg/graph")
async def api_get_kg_graph(
    request: Request,
    space_id: str = "",
    q: str = "",
    doc_id: str = "",
    entity_id: str = "",
    hops: int = 2,
    limit: int = 40,
    authorization: str | None = Header(None),
):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    sub = auth.query_kg_subgraph(owner, query=q, space_id=space_id, doc_id=doc_id, entity_id=entity_id, hops=hops, limit=limit)
    return _attach_sid_if_minted({"graph": sub, "ontology": auth.get_kg_ontology(owner, space_id=space_id)}, request, minted)


@app.post("/api/kg/entities")
async def api_upsert_kg_entity(req: KgEntityRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    try:
        ent, merged = auth.upsert_kg_entity(
            owner_key=owner,
            name=req.name,
            entity_type=req.entity_type,
            summary=req.summary,
            aliases=req.aliases,
            space_id=req.space_id,
            doc_id=req.doc_id,
            page=req.page,
            quote=req.quote,
            source_agent=req.source_agent,
            confidence=req.confidence,
        )
        return _attach_sid_if_minted({"ok": True, "merged": merged, "entity": ent}, request, minted)
    except ValueError as ve:
        return _attach_sid_if_minted({"error": str(ve)}, request, minted, status_code=400)


@app.patch("/api/kg/entities/{entity_id}")
async def api_patch_kg_entity(entity_id: str, req: KgStatusPatchRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.set_kg_entity_status(owner, entity_id, req.status)
    return _attach_sid_if_minted({"ok": ok}, request, minted, status_code=200 if ok else 404)


@app.delete("/api/kg/entities/{entity_id}")
async def api_delete_kg_entity(entity_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.delete_kg_entity(owner, entity_id)
    return _attach_sid_if_minted({"ok": ok}, request, minted)


@app.post("/api/kg/edges")
async def api_add_kg_edge(req: KgEdgeRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    try:
        edge = auth.add_kg_edge(
            owner_key=owner,
            from_entity=req.from_entity,
            relation_type=req.relation_type,
            to_entity=req.to_entity,
            evidence_text=req.evidence_text,
            space_id=req.space_id,
            doc_id=req.doc_id,
            page=req.page,
            quote=req.quote,
            source_agent=req.source_agent,
            confidence=req.confidence,
            from_type=req.from_type,
            to_type=req.to_type,
        )
        return _attach_sid_if_minted({"ok": True, "edge": edge}, request, minted)
    except ValueError as ve:
        return _attach_sid_if_minted({"error": str(ve)}, request, minted, status_code=400)


@app.delete("/api/kg/edges/{edge_id}")
async def api_delete_kg_edge(edge_id: str, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    ok = auth.delete_kg_edge(owner, edge_id)
    return _attach_sid_if_minted({"ok": ok}, request, minted)


class KgImportRequest(BaseModel):
    text: str
    source_agent: str = "External Assistant"
    space_id: str = ""
    doc_id: str = ""


@app.get("/api/kg/brief")
async def api_get_mnjm_brief(
    request: Request,
    q: str = "",
    space_id: str = "",
    doc_id: str = "",
    limit: int = 25,
    authorization: str | None = Header(None),
):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    brief = auth.export_mnjm_brief(owner, query=q, space_id=space_id, doc_id=doc_id, limit=limit)
    return _attach_sid_if_minted({"ok": True, **brief}, request, minted)


@app.post("/api/kg/import")
async def api_import_mnjm_text(req: KgImportRequest, request: Request, authorization: str | None = Header(None)):
    owner, minted = _workspace_owner(request, authorization, mint=True)
    try:
        summary = auth.import_mnjm_text(
            owner_key=owner,
            text=req.text,
            source_agent=req.source_agent,
            space_id=req.space_id,
            doc_id=req.doc_id,
        )
        return _attach_sid_if_minted(summary, request, minted)
    except ValueError as ve:
        return _attach_sid_if_minted({"error": str(ve)}, request, minted, status_code=400)


@app.get("/mnjm", response_class=HTMLResponse)
async def mnjm_standalone_page(request: Request):
    """Browser-agent-native & full-screen standalone Mnjm page (zero modals, semantic forms, WebMCP-enabled)."""
    html_doc = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Mnjm — Mnfz Shared Knowledge Space</title>
<meta name="description" content="Mnjm is the shared knowledge space inside Mnfz — browse, search, add, link, and import structured reading ideas grounded to exact PDF pages." />
<link rel="icon" type="image/png" href="/assets/mnfz-logo.png" />
<style>
  :root{--bg:#f6f8fc;--card:#fff;--ink:#1f1f1f;--sub:#5f6368;--pri:#0b57d0;--pri-soft:#d3e3fd;--line:#dde3ea;}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;line-height:1.5}
  header{background:var(--card);border-bottom:1px solid var(--line);padding:14px 24px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
  .brand{display:flex;align-items:center;gap:10px;text-decoration:none;color:var(--ink);font-weight:700;font-size:18px}
  main{max-width:1120px;margin:24px auto;padding:0 20px 48px;display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:20px;align-items:start}
  @media(max-width:860px){main{grid-template-columns:minmax(0,1fr)}}
  .card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;display:flex;flex-direction:column;gap:12px}
  h1,h2,h3{margin:0}
  h2{font-size:16px}
  .sub{font-size:13px;color:var(--sub)}
  .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
  .grid2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px}
  input,select,textarea{width:100%;min-width:0;padding:9px 11px;border-radius:10px;border:1px solid var(--line);font:inherit;font-size:13px;background:#fff;color:var(--ink)}
  button,.btn{border:0;border-radius:999px;padding:8px 16px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:6px;text-decoration:none}
  .btn-pri{background:var(--pri);color:#fff}
  .btn-tonal{background:var(--pri-soft);color:var(--pri)}
  .btn-ghost{background:#eef2f7;color:var(--ink)}
  .item{padding:11px 13px;border-radius:12px;border:1px solid var(--line);background:#fafcff;display:flex;flex-direction:column;gap:5px}
  .pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;background:var(--pri-soft);color:var(--pri)}
  .edge-row{font-size:12.5px;padding:7px 10px;border-radius:10px;border:1px solid var(--line);background:#fff}
  #statusBar{font-size:13px;padding:9px 13px;border-radius:10px;background:#eef7f0;color:#14532d;display:none}
  #statusBar.err{background:#fce8e6;color:#a50e0e}
  pre{margin:0;padding:11px;border-radius:10px;background:#f8fafd;border:1px solid var(--line);font-size:12px;white-space:pre-wrap;max-height:220px;overflow:auto}
</style>
</head>
<body>
<header>
  <a class="brand" href="/">
    <svg width="32" height="34" viewBox="0 0 54 52" aria-hidden="true">
      <g transform="translate(12.0, 1.2) rotate(45 24 14)">
        <path d="M 11.5 6.8 Q 24 1.5 36.5 6.8" fill="none" stroke="#1a73e8" stroke-width="2.3" stroke-linecap="round"/>
        <path d="M 14.5 11.2 Q 24 6.8 33.5 11.2" fill="none" stroke="#1a73e8" stroke-width="2.4" stroke-linecap="round"/>
        <path d="M 17.5 15.6 Q 24 12.2 30.5 15.6" fill="none" stroke="#1a73e8" stroke-width="2.5" stroke-linecap="round"/>
      </g>
      <line x1="19.5" y1="26" x2="14.5" y2="20" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/><circle cx="14.2" cy="19.4" r="2.3" fill="#1a73e8"/>
      <line x1="28.5" y1="26" x2="33.5" y2="18.2" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/><circle cx="33.8" cy="17.6" r="2.4" fill="#1a73e8"/>
      <rect x="8.5" y="25.5" width="31" height="22.5" rx="6.5" fill="#f3f7ff" stroke="#1b2640" stroke-width="2.4"/>
      <circle cx="18.2" cy="34.2" r="2.1" fill="#1b2640"/><circle cx="29.8" cy="34.2" r="2.1" fill="#1b2640"/>
      <path d="M 16.4 39.2 Q 24 45.2 31.6 39.2" fill="none" stroke="#1b2640" stroke-width="2.4" stroke-linecap="round"/>
    </svg>
    <span>Mnjm <span style="font-weight:400;color:var(--sub);font-size:14px">by Mnfz</span></span>
  </a>
  <div class="row">
    <button type="button" class="btn btn-tonal" id="copyBriefTopBtn">Copy Compact Brief</button>
    <a class="btn btn-ghost" href="/">← Back to Mnfz Reader</a>
  </div>
</header>

<main>
  <section class="card" aria-label="Mnjm Ideas and Connections">
    <div class="row" style="justify-content:space-between">
      <div>
        <h1 style="font-size:20px">Mnjm Knowledge Space</h1>
        <div class="sub">Every idea and connection stays linked to its exact PDF page across Mnfz and your assistants.</div>
      </div>
      <span class="pill" id="mnjmCountPill">0 ideas</span>
    </div>
    <div id="statusBar" role="status" aria-live="polite"></div>
    <form id="filterForm" class="row" style="flex-wrap:nowrap">
      <label for="filterInput" style="position:absolute;left:-9999px">Search Mnjm</label>
      <input id="filterInput" type="search" placeholder="Search Mnjm by concept, claim, or keyword..." />
      <button type="submit" class="btn btn-tonal" style="flex-shrink:0">Filter</button>
    </form>
    <div id="ideasList" style="display:flex;flex-direction:column;gap:8px"></div>
    <div id="edgesWrap" style="display:flex;flex-direction:column;gap:6px"></div>
    <details>
      <summary style="cursor:pointer;font-weight:600;font-size:13px">Compact Brief Preview (<span id="briefTokCount">0</span> tokens)</summary>
      <pre id="briefPreview" style="margin-top:8px">Loading...</pre>
    </details>
  </section>

  <aside style="display:flex;flex-direction:column;gap:16px">
    <form class="card" id="addIdeaForm" aria-label="Add idea to Mnjm">
      <h2>+ Add Idea to Mnjm</h2>
      <div class="grid2">
        <div>
          <label for="ideaName" class="sub">Name</label>
          <input id="ideaName" required placeholder="e.g. ORAFT" />
        </div>
        <div>
          <label for="ideaType" class="sub">Category</label>
          <select id="ideaType"></select>
        </div>
      </div>
      <div>
        <label for="ideaSummary" class="sub">Summary</label>
        <input id="ideaSummary" placeholder="Short explanation (optional)" />
      </div>
      <div class="grid2">
        <div>
          <label for="ideaAliases" class="sub">Aliases (comma-separated)</label>
          <input id="ideaAliases" placeholder="e.g. ORAFT loop" />
        </div>
        <div>
          <label for="ideaPage" class="sub">PDF Page (optional)</label>
          <input id="ideaPage" type="number" min="1" placeholder="e.g. 6" />
        </div>
      </div>
      <div class="row" style="justify-content:flex-end">
        <button type="submit" class="btn btn-pri">Add Idea</button>
      </div>
    </form>

    <form class="card" id="linkIdeasForm" aria-label="Link two ideas">
      <h2>+ Link Two Ideas</h2>
      <div class="grid2">
        <div>
          <label for="edgeFrom" class="sub">From</label>
          <input id="edgeFrom" required placeholder="Source idea" />
        </div>
        <div>
          <label for="edgeTo" class="sub">To</label>
          <input id="edgeTo" required placeholder="Target idea" />
        </div>
      </div>
      <div class="row">
        <select id="edgeRel" aria-label="Relation type" style="flex:1"></select>
        <button type="submit" class="btn btn-tonal">Connect</button>
      </div>
    </form>

    <form class="card" id="importForm" aria-label="Import assistant reply into Mnjm">
      <h2>Import from Any Assistant</h2>
      <div class="sub">Paste JSON or bullet lines (<code>- [Concept] Name: summary (p. 6)</code>, <code>A -> SUPPORTS -> B</code>, <code>Note (p. 6): ...</code>).</div>
      <textarea id="importText" rows="4" required placeholder="- [Method] ORAFT: Grounded learning loop (p. 6)&#10;- Bridging Ontology -> SUPPORTS -> ORAFT"></textarea>
      <div class="row" style="justify-content:space-between">
        <input id="importAgent" value="External Assistant" aria-label="Assistant name" style="flex:1;max-width:200px" />
        <button type="submit" class="btn btn-pri">Import to Mnjm</button>
      </div>
    </form>
  </aside>
</main>

<script>
const tok = localStorage.getItem('mnfz_token') || '';
function hdrs(json = true) {
  const h = {};
  if (json) h['Content-Type'] = 'application/json';
  if (tok) h['Authorization'] = 'Bearer ' + tok;
  return h;
}
function showMsg(msg, isErr = false) {
  const el = document.getElementById('statusBar');
  el.textContent = msg;
  el.className = isErr ? 'err' : '';
  el.style.display = 'block';
}
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
let _latestBrief = '';

async function loadAll(q = '') {
  const [gRes, bRes] = await Promise.all([
    fetch('/api/kg/graph?limit=50' + (q ? '&q=' + encodeURIComponent(q) : ''), { credentials: 'same-origin', headers: hdrs(false) }),
    fetch('/api/kg/brief?limit=25' + (q ? '&q=' + encodeURIComponent(q) : ''), { credentials: 'same-origin', headers: hdrs(false) }),
  ]);
  const gData = await gRes.json();
  const bData = await bRes.json();
  const graph = gData.graph || { entities: [], edges: [], total_entities: 0 };
  const ont = gData.ontology || { entity_types: [], relation_types: [] };

  document.getElementById('mnjmCountPill').textContent = (graph.total_entities || 0) + ' ideas';
  const typeSel = document.getElementById('ideaType');
  if (!typeSel.options.length) typeSel.innerHTML = ont.entity_types.map(t => `<option value="${esc(t)}">${esc(t)}</option>`).join('');
  const relSel = document.getElementById('edgeRel');
  if (!relSel.options.length) relSel.innerHTML = ont.relation_types.map(r => `<option value="${esc(r)}">${esc(r)}</option>`).join('');

  const ents = graph.entities || [];
  const edges = graph.edges || [];
  const byId = Object.fromEntries(ents.map(e => [e.id, e.name]));

  document.getElementById('ideasList').innerHTML = ents.length
    ? ents.map(e => `
        <article class="item" data-entity-id="${esc(e.id)}">
          <div class="row" style="justify-content:space-between">
            <div class="row"><span class="pill">${esc(e.type)}</span><strong dir="auto">${esc(e.name)}</strong></div>
            <span class="sub">${esc(e.source_agent)}${e.page ? ' · p. ' + e.page : ''}</span>
          </div>
          ${e.summary ? `<div dir="auto" style="font-size:13px">${esc(e.summary)}</div>` : ''}
          <div class="row">
            ${e.deep_link ? `<a class="btn btn-tonal" style="padding:4px 10px;font-size:12px" href="${esc(e.deep_link)}">Open Page ${e.page || 1} →</a>` : ''}
            <button type="button" class="btn btn-ghost" style="padding:4px 10px;font-size:12px" onclick="delEnt('${esc(e.id)}')">Delete</button>
          </div>
        </article>`).join('')
    : '<div class="sub" style="padding:14px;text-align:center">Mnjm is empty — add your first idea on the right, or import notes from any assistant.</div>';

  document.getElementById('edgesWrap').innerHTML = edges.length
    ? '<h3>Connections</h3>' + edges.map(ed => `<div class="edge-row"><strong>${esc(byId[ed.from_id] || ed.from_id)}</strong> <span style="color:var(--pri);font-weight:700">—${esc(ed.relation)}→</span> <strong>${esc(byId[ed.to_id] || ed.to_id)}</strong>${ed.evidence ? ' · ' + esc(ed.evidence) : ''}</div>`).join('')
    : '';

  _latestBrief = bData.brief_markdown || '';
  document.getElementById('briefTokCount').textContent = '~' + (bData.approx_tokens || 0);
  document.getElementById('briefPreview').textContent = _latestBrief;
}

window.delEnt = async function(id) {
  await fetch('/api/kg/entities/' + encodeURIComponent(id), { method: 'DELETE', credentials: 'same-origin', headers: hdrs(false) });
  showMsg('Removed from Mnjm.');
  loadAll(document.getElementById('filterInput').value.trim());
};

document.getElementById('filterForm').addEventListener('submit', e => {
  e.preventDefault();
  loadAll(document.getElementById('filterInput').value.trim());
});

document.getElementById('copyBriefTopBtn').addEventListener('click', async () => {
  if (!_latestBrief) return;
  try { await navigator.clipboard.writeText(_latestBrief); showMsg('Copied compact Mnjm brief! Paste it into any assistant.'); }
  catch (_) { showMsg('Select and copy from the Brief Preview below.'); }
});

document.getElementById('addIdeaForm').addEventListener('submit', async e => {
  e.preventDefault();
  const name = document.getElementById('ideaName').value.trim();
  const entity_type = document.getElementById('ideaType').value;
  const summary = document.getElementById('ideaSummary').value.trim();
  const aliases = document.getElementById('ideaAliases').value.split(',').map(x => x.trim()).filter(Boolean);
  const pageRaw = document.getElementById('ideaPage').value.trim();
  const res = await fetch('/api/kg/entities', {
    method: 'POST', credentials: 'same-origin', headers: hdrs(true),
    body: JSON.stringify({ name, entity_type, summary, aliases, page: pageRaw ? Number(pageRaw) : null, source_agent: 'user' }),
  });
  const d = await res.json();
  if (!res.ok) { showMsg(d.error || 'Could not add idea.', true); return; }
  document.getElementById('ideaName').value = '';
  document.getElementById('ideaSummary').value = '';
  document.getElementById('ideaAliases').value = '';
  showMsg(d.merged ? `Merged into existing "${d.entity.name}" in Mnjm.` : `Added "${d.entity.name}" to Mnjm.`);
  loadAll(document.getElementById('filterInput').value.trim());
});

document.getElementById('linkIdeasForm').addEventListener('submit', async e => {
  e.preventDefault();
  const from_entity = document.getElementById('edgeFrom').value.trim();
  const to_entity = document.getElementById('edgeTo').value.trim();
  const relation_type = document.getElementById('edgeRel').value;
  const res = await fetch('/api/kg/edges', {
    method: 'POST', credentials: 'same-origin', headers: hdrs(true),
    body: JSON.stringify({ from_entity, to_entity, relation_type, source_agent: 'user' }),
  });
  const d = await res.json();
  if (!res.ok) { showMsg(d.error || 'Could not link ideas.', true); return; }
  document.getElementById('edgeFrom').value = '';
  document.getElementById('edgeTo').value = '';
  showMsg(`Linked via ${relation_type}.`);
  loadAll(document.getElementById('filterInput').value.trim());
});

document.getElementById('importForm').addEventListener('submit', async e => {
  e.preventDefault();
  const text = document.getElementById('importText').value.trim();
  const source_agent = document.getElementById('importAgent').value.trim() || 'External Assistant';
  const res = await fetch('/api/kg/import', {
    method: 'POST', credentials: 'same-origin', headers: hdrs(true),
    body: JSON.stringify({ text, source_agent }),
  });
  const d = await res.json();
  if (!res.ok) { showMsg(d.error || 'Import failed.', true); return; }
  document.getElementById('importText').value = '';
  showMsg(`Imported: ${d.entities_added} added, ${d.entities_merged} merged, ${d.relations_added} linked, ${d.notes_added} notes.`);
  loadAll(document.getElementById('filterInput').value.trim());
});

// Register WebMCP tools for browser-native AI assistants (safe no-op when unsupported)
(function registerMnjmWebMcp() {
  const mc = navigator.modelContext;
  if (!mc || typeof mc.registerTool !== 'function') return;
  const reg = (name, description, inputSchema, execute) => {
    try { mc.registerTool({ name, description, inputSchema, execute }); } catch (_) {}
  };
  reg('mnjm_get_brief', 'Return compact Mnjm knowledge brief for this user.', { type: 'object', properties: { query: { type: 'string' } } },
    async (args = {}) => (await fetch('/api/kg/brief?q=' + encodeURIComponent(args.query || ''), { credentials: 'same-origin', headers: hdrs(false) })).json());
  reg('mnjm_add_idea', 'Add or merge an idea in Mnjm.', { type: 'object', required: ['name'], properties: { name: { type: 'string' }, entity_type: { type: 'string' }, summary: { type: 'string' }, page: { type: 'integer' } } },
    async (args = {}) => {
      const r = await (await fetch('/api/kg/entities', { method: 'POST', credentials: 'same-origin', headers: hdrs(true), body: JSON.stringify({ ...args, source_agent: 'Browser Agent' }) })).json();
      loadAll(); return r;
    });
  reg('mnjm_link_ideas', 'Connect two ideas in Mnjm using an ontology relation.', { type: 'object', required: ['from_entity', 'relation_type', 'to_entity'], properties: { from_entity: { type: 'string' }, relation_type: { type: 'string' }, to_entity: { type: 'string' }, evidence_text: { type: 'string' } } },
    async (args = {}) => {
      const r = await (await fetch('/api/kg/edges', { method: 'POST', credentials: 'same-origin', headers: hdrs(true), body: JSON.stringify({ ...args, source_agent: 'Browser Agent' }) })).json();
      loadAll(); return r;
    });
  reg('mnjm_import_text', 'Import structured notes/ideas/relations into Mnjm.', { type: 'object', required: ['text'], properties: { text: { type: 'string' }, source_agent: { type: 'string' } } },
    async (args = {}) => {
      const r = await (await fetch('/api/kg/import', { method: 'POST', credentials: 'same-origin', headers: hdrs(true), body: JSON.stringify(args) })).json();
      loadAll(); return r;
    });
})();

loadAll();
</script>
</body>
</html>"""
    return HTMLResponse(content=html_doc, headers={"Cache-Control": "no-cache"})


# ── Mnfz Desktop waitlist ─────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class WaitlistRequest(BaseModel):
    name:  str = ""
    email: str = ""


DESKTOP_FILES = {"mac": ("mac", "Mnfz-Apple-Silicon.zip"),
                 "windows": ("win", "Mnfz-Windows-x64.exe")}


def desktop_asset(platform: str):
    """Only serve an explicitly enabled local build or a configured release URL."""
    folder, filename = DESKTOP_FILES[platform]
    key = platform.upper()
    url = os.environ.get(f"MNFZ_{key}_DOWNLOAD_URL", "").strip()
    if re.fullmatch(r"https://[^/\s]+/[^\s]+", url):
        return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})
    path = os.path.join(os.path.dirname(__file__), "output", folder, filename)
    if os.environ.get(f"MNFZ_PREVIEW_{key}") == "1" and os.path.isfile(path):
        return FileResponse(path, filename=filename)
    return None


@app.get("/desktop")
def desktop_page():
    with open("desktop.html", "r", encoding="utf-8") as f:
        html = f.read()
    for platform in DESKTOP_FILES:
        download = desktop_asset(platform)
        preview = isinstance(download, FileResponse) or os.environ.get(f"MNFZ_PREVIEW_{platform.upper()}") == "1"
        state = "pending" if not download else "preview" if preview else "ready"
        html = html.replace(f"__{platform.upper()}_RELEASE__", state)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.api_route("/desktop/download", methods=["GET", "HEAD"])
def download_desktop():
    return desktop_asset("mac") or RedirectResponse("/desktop", status_code=302)


@app.get("/chrome-extension.zip")
def download_chrome_extension_zip():
    """Package and serve the Manifest V3 Mnfz Chrome extension as a ready-to-load ZIP."""
    import io
    import zipfile
    from pathlib import Path

    ext_dir = Path(__file__).resolve().parent / "chrome-extension"
    if not ext_dir.is_dir():
        raise HTTPException(status_code=404, detail="Chrome extension not found")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(ext_dir.rglob("*")):
            if p.is_file() and not p.name.startswith("."):
                zf.write(p, arcname=f"mnfz-chrome-extension/{p.relative_to(ext_dir).as_posix()}")
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="mnfz-chrome-extension.zip"',
            "Cache-Control": "no-store, max-age=0",
        },
    )


@app.get("/install.sh")
def mac_install_script():
    url = os.environ.get("MNFZ_MAC_DOWNLOAD_URL", "").strip()
    if not re.fullmatch(r"https://[^/\s]+/[^\s]+", url):
        return Response("echo 'Mnfz Mac release is not configured yet.' >&2; exit 1\n",
                        status_code=404, media_type="text/plain; charset=utf-8")
    sha_url = url + ".sha256"
    script = f"""#!/bin/sh
set -eu

echo "Installing Mnfz for Mac (Apple Silicon)..."

if [ "$(uname -s)" != "Darwin" ]; then
  echo "Error: This installer is for macOS only." >&2
  exit 1
fi

if [ "$(uname -m)" != "arm64" ]; then
  echo "Error: Mnfz for Mac requires Apple Silicon (M1 or newer)." >&2
  exit 1
fi

TMP_DIR="$(mktemp -d /tmp/mnfz-install.XXXXXX)"
cleanup() {{ rm -rf "$TMP_DIR"; }}
trap cleanup EXIT

ZIP_PATH="$TMP_DIR/Mnfz-Apple-Silicon.zip"
SHA_PATH="$TMP_DIR/Mnfz-Apple-Silicon.zip.sha256"
APP_DIR="$HOME/Applications"
TARGET="$APP_DIR/Mnfz.app"

echo "Downloading Mnfz (~1.9 GB)..."
curl -fL --progress-bar "{url}" -o "$ZIP_PATH"

if curl -fsSL "{sha_url}" -o "$SHA_PATH" 2>/dev/null; then
  echo "Verifying download integrity (SHA-256)..."
  EXPECTED="$(awk '{{print $1}}' "$SHA_PATH" | head -n 1)"
  ACTUAL="$(shasum -a 256 "$ZIP_PATH" | awk '{{print $1}}')"
  if [ -n "$EXPECTED" ] && [ "$EXPECTED" != "$ACTUAL" ]; then
    echo "Error: Checksum mismatch. Download may be corrupted." >&2
    exit 1
  fi
fi

echo "Extracting Mnfz.app..."
ditto -x -k "$ZIP_PATH" "$TMP_DIR"
if [ ! -d "$TMP_DIR/Mnfz.app" ]; then
  echo "Error: Mnfz.app was not found inside the archive." >&2
  exit 1
fi

mkdir -p "$APP_DIR"
if [ -d "$TARGET" ]; then
  echo "Replacing previous copy in $TARGET (your library and voices are kept)..."
  rm -rf "$TARGET"
fi
mv "$TMP_DIR/Mnfz.app" "$TARGET"

echo "Done! Opening Mnfz..."
open "$TARGET"
"""
    return Response(script, media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-store"})


@app.api_route("/desktop/download/windows", methods=["GET", "HEAD"])
def download_windows():
    return desktop_asset("windows") or RedirectResponse("/desktop", status_code=302)


@app.post("/waitlist")
async def join_waitlist(req: WaitlistRequest):
    name = (req.name or "").strip()
    email = (req.email or "").strip().lower()
    if len(name) < 2:
        return JSONResponse({"error": "Please enter your name.", "code": "invalid_name"}, status_code=400)
    if not _EMAIL_RE.match(email):
        return JSONResponse({"error": "Please enter a valid email address.", "code": "invalid_email"}, status_code=400)
    status = auth.add_waitlist_entry(name, email, "mnfz-desktop")
    return {"ok": True, "status": status}


@app.get("/admin/waitlist")
def admin_waitlist(key: str = ""):
    """Admin view of waitlist sign-ups. Gated by the ADMIN_KEY env var."""
    admin_key = os.environ.get("ADMIN_KEY", "")
    if not admin_key or not secrets.compare_digest(key, admin_key):
        raise HTTPException(status_code=403, detail="Forbidden")

    entries = auth.get_waitlist_entries()
    rows = []
    for i, e in enumerate(entries, 1):
        try:
            dt = datetime.fromtimestamp(e.get("created_at") or 0, tz=timezone.utc)
            when = dt.strftime("%Y-%m-%d %H:%M UTC")
        except Exception:
            when = ""
        rows.append(
            f"<tr><td>{i}</td>"
            f"<td>{_html.escape(str(e.get('name','')))}</td>"
            f"<td>{_html.escape(str(e.get('email','')))}</td>"
            f"<td>{_html.escape(str(e.get('product','')))}</td>"
            f"<td>{_html.escape(when)}</td></tr>"
        )
    body = "".join(rows) or '<tr><td colspan="5" style="text-align:center;color:#888;padding:24px">لا توجد تسجيلات بعد.</td></tr>'
    page = f"""<!doctype html><html lang="ar" dir="rtl"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>قائمة انتظار منفذ لسطح المكتب</title>
<style>
  body{{font-family:system-ui,-apple-system,'Segoe UI',Tahoma,sans-serif;background:#0f1722;color:#e8eef4;margin:0;padding:32px}}
  h1{{font-size:1.4rem;margin:0 0 4px}}
  .sub{{color:#9fb0c0;font-size:.9rem;margin-bottom:24px}}
  table{{width:100%;border-collapse:collapse;background:#16212e;border-radius:12px;overflow:hidden}}
  th,td{{padding:11px 14px;text-align:right;border-bottom:1px solid #233140;font-size:.9rem}}
  th{{background:#1d2a39;color:#c9a227;font-weight:700}}
  tr:last-child td{{border-bottom:none}}
  td{{color:#dce6ef}}
  .count{{display:inline-block;background:#c9a227;color:#0f1722;font-weight:800;border-radius:999px;padding:2px 12px;font-size:.85rem}}
</style></head><body>
<h1>قائمة انتظار — منفذ لسطح المكتب</h1>
<div class="sub">إجمالي التسجيلات: <span class="count">{len(entries)}</span></div>
<table><thead><tr><th>#</th><th>الاسم</th><th>البريد الإلكتروني</th><th>المنتج</th><th>تاريخ التسجيل</th></tr></thead>
<tbody>{body}</tbody></table>
</body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "no-store, max-age=0"})


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/")
def read_root():
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    html = html.replace("__GOOGLE_CLIENT_ID_PLACEHOLDER__", client_id)
    html = html.replace("__MNFZ_MODE__", "desktop" if DESKTOP else "cloud")
    return HTMLResponse(
        html,
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@app.get("/assets/{filename}")
def serve_static_asset(filename: str):
    safe_name = os.path.basename(filename)
    if safe_name != filename or not re.fullmatch(r"mnfz-logo(-[a-z0-9]+)*\.png", safe_name):
        return JSONResponse({"error": "Not found"}, status_code=404)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", safe_name)
    if not os.path.isfile(path):
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})

_SAMPLE_PDF_CACHE: dict[str, bytes] = {}

def _build_sample_pdf(lang: str) -> bytes:
    if lang in _SAMPLE_PDF_CACHE:
        return _SAMPLE_PDF_CACHE[lang]
    if lang == "ar":
        static_ar = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "Mnfz-Sample-Arabic.pdf")
        if os.path.isfile(static_ar):
            with open(static_ar, "rb") as f:
                data = f.read()
            _SAMPLE_PDF_CACHE[lang] = data
            return data
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    if lang == "ar":
        html = (
            '<html lang="ar" dir="rtl"><body style="font-size:14pt;line-height:1.7;'
            'direction:rtl;text-align:right;color:#1f1f1f;">'
            '<h2>مرحباً بك في منفذ</h2>'
            '<p>منفذ قارئ صوتي مجاني ومفتوح المصدر لملفات PDF باللغتين العربية والإنجليزية. '
            'اضغط على زر التشغيل أو انقر على أي كلمة للاستماع مع تظليل متزامن.</p>'
            '<p>يمكنك أيضاً تفعيل قلم التظليل الأحمر لإضافة ملاحظاتك الدراسية على الهامش '
            'وتصديرها لاحقاً بسهولة.</p>'
            '</body></html>'
        )
        import io
        buf = io.BytesIO()
        writer = fitz.DocumentWriter(buf)
        story = fitz.Story(html)
        rect = fitz.paper_rect("a4")
        where = rect + (60, 60, -60, -60)
        more = 1
        while more:
            dev = writer.begin_page(rect)
            more, _ = story.place(where)
            story.draw(dev)
            writer.end_page()
        writer.close()
        data = buf.getvalue()
    else:
        page.insert_text((72, 84), "Welcome to Mnfz", fontsize=22)
        page.insert_textbox(
            fitz.Rect(72, 118, 523, 420),
            "Mnfz is a free, open PDF-to-speech reader for English and Arabic documents. "
            "Press Play or click any word on this page to listen with synchronized word highlighting.\n\n"
            "Try the Red Pen tool to highlight a passage and attach a margin sticky note. "
            "You can copy or export your study notes at any time, adjust reading speed, "
            "and search directly inside long documents.\n\n"
            "When you are ready, open any PDF from your device to begin reading.",
            fontsize=13,
        )
        data = doc.tobytes(deflate=True)
    doc.close()
    _SAMPLE_PDF_CACHE[lang] = data
    return data


@app.get("/samples/{lang}")
def get_sample_pdf(lang: str):
    if lang not in ("en", "ar"):
        raise HTTPException(status_code=404, detail="Unknown sample")
    filename = "Mnfz-Sample-Arabic.pdf" if lang == "ar" else "Mnfz-Sample-English.pdf"
    return Response(
        content=_build_sample_pdf(lang),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"', "Cache-Control": "public, max-age=3600"},
    )


@app.get("/voices")
def list_voices(request: Request, debug: int = 0, authorization: str | None = Header(None)):
    voices = []
    # Piper: each .onnx in models/
    try:
        for f in sorted(os.listdir(MODELS_DIR)):
            if f.endswith(".onnx"):
                name = f[:-5]
                voices.append({
                    "name":   name,
                    "engine": "piper",
                    "label":  name.replace("_", " ").replace("-", " · "),
                })
    except Exception:
        pass
    # Kokoro premium voices, if the kokoro package is installed.
    kokoro_status = kokoro_voice.availability()
    if kokoro_status["available"]:
        voices.extend(kokoro_voice.list_voices())
    elif debug and not DESKTOP:
        voices.append({
            "name": "",
            "engine": "kokoro",
            "label": kokoro_voice.unavailable_label(kokoro_status),
            "disabled": True,
            "placeholder": True,
            "diagnostics": kokoro_status,
        })
    # Azure Arabic neural voices, only when actually enabled (never leak dev placeholders).
    if not DESKTOP and azure_voice.is_available():
        voices.extend(azure_voice.list_voices())
    # tiny-voca Arabic voice, if its model files are in models/.
    voices.extend(tinyvoca_voice.list_voices())
    # Voice clone profiles scoped to this caller on cloud (or local on desktop).
    owner, _ = _voice_owner(request, authorization, mint=False)
    voices.extend(voice_clone.list_voices(owner=owner))
    return {"voices": voices, "kokoro": kokoro_status}

_ALEFS = frozenset("اأإآ")
_LAM_ALEF_CANDIDATE = re.compile("[اأإآ]ل")


def _is_reversed_lam_alef(alef: dict, lam: dict) -> bool:
    # The ligature glyph comes out as a zero-width alef sitting on the lam's left edge.
    ax0, _, ax1, _ = alef["bbox"]
    return (alef["c"] in _ALEFS and lam["c"] == "ل"
            and ax1 - ax0 < 0.01 and abs(ax0 - lam["bbox"][2]) < 0.5)


def _fix_reversed_lam_alef(page, textpage, words: list) -> list:
    """Some PDF fonts map the لا / لأ ligature glyph to its two letters in reverse,
    so الأزمة is extracted as األزمة. Swap them back, word by word, only where
    the word's own characters show that glyph."""
    candidates = [i for i, w in enumerate(words) if _LAM_ALEF_CANDIDATE.search(w[4])]
    if not candidates:
        return words
    lines = {}
    for block in page.get_text("rawdict", textpage=textpage)["blocks"]:
        for line_no, line in enumerate(block.get("lines", ())):
            lines[(block["number"], line_no)] = [c for s in line["spans"] for c in s["chars"]]
    fixed = list(words)
    for i in candidates:
        x0, y0, x1, y1, text, block_no, line_no = words[i][:7]
        chars = [c for c in lines.get((block_no, line_no), ())
                 if not c["c"].isspace()
                 and x0 - 0.01 <= (c["bbox"][0] + c["bbox"][2]) / 2 <= x1 + 0.01
                 and y0 - 0.01 <= (c["bbox"][1] + c["bbox"][3]) / 2 <= y1 + 0.01]
        if "".join(c["c"] for c in chars) != text:
            continue  # can't line the characters up with the word: leave it alone
        out, j = list(text), 0
        while j < len(chars) - 1:
            if _is_reversed_lam_alef(chars[j], chars[j + 1]):
                out[j], out[j + 1] = out[j + 1], out[j]
                j += 2
            else:
                j += 1
        if out != list(text):
            fixed[i] = (*words[i][:4], "".join(out), *words[i][5:])
    return fixed


def _page_words(doc, index: int) -> tuple[list, float, float]:
    page = doc[index]
    textpage = page.get_textpage(flags=fitz.TEXTFLAGS_WORDS)
    words = page.get_text("words", textpage=textpage)
    return _fix_reversed_lam_alef(page, textpage, words), page.rect.width, page.rect.height

class _PdfError(Exception):
    def __init__(self, status: int, message: str, code: str):
        self.status = status
        self.message = message
        self.code = code


def _extract_toc_from_doc(doc) -> list[dict]:
    chapters: list[dict] = []
    try:
        toc = doc.get_toc(simple=True) or []
        for entry in toc[:300]:
            if len(entry) >= 3:
                lvl, title, page = int(entry[0] or 1), clean_extracted_text(str(entry[1] or "")), int(entry[2] or 1)
                if title and page >= 1:
                    chapters.append({"title": title[:240], "page": page, "level": max(1, min(6, lvl))})
    except Exception:
        pass
    return chapters


_HEADING_FALLBACK_RE = re.compile(
    r"^(?:chapter\s+\d+|ch\.?\s*\d+|section\s+\d+|part\s+\d+|\d+(?:\.\d+){0,2}\.?\s+[A-Z\u0600-\u06FF]|"
    r"الفصل\s+\S+|الباب\s+\S+|المبحث\s+\S+|الوحدة\s+\S+)",
    re.IGNORECASE,
)


def _infer_chapters_from_pages(pages: list[dict]) -> list[dict]:
    """Fallback chapter/section scan for PDFs without an embedded outline."""
    chapters: list[dict] = []
    seen: set[tuple[str, int]] = set()
    for p_idx, p in enumerate(pages, start=1):
        by_line: dict[tuple[int, int], list[dict]] = {}
        for w in p.get("words") or []:
            if w.get("skip"):
                continue
            by_line.setdefault((w["block"], w["line"]), []).append(w)
        for line_words in by_line.values():
            if not (1 <= len(line_words) <= 14):
                continue
            line_txt = " ".join(w["text"] for w in line_words).strip()
            if len(line_txt) < 3 or len(line_txt) > 140:
                continue
            avg_ratio = sum(float(w.get("font_ratio") or 1.0) for w in line_words) / len(line_words)
            if _HEADING_FALLBACK_RE.match(line_txt) or (avg_ratio >= 1.25 and len(line_words) <= 10):
                key = (line_txt.lower(), p_idx)
                if key not in seen:
                    seen.add(key)
                    lvl = 1 if (avg_ratio >= 1.3 or re.match(r"^(?:chapter|الفصل|الباب|\d+\s+)", line_txt, re.I)) else 2
                    chapters.append({"title": line_txt, "page": p_idx, "level": lvl})
                    if len(chapters) >= 200:
                        return chapters
    return chapters


def _read_pdf_with_toc(pdf_bytes: bytes, password: str = "") -> tuple[list[tuple[list, float, float]], list[dict]]:
    with _fitz_lock:
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        except Exception as exc:
            raise _PdfError(400, "Could not open this PDF file. It may be corrupted.", "invalid_pdf") from exc
        if doc.needs_pass:
            if not password or not doc.authenticate(password):
                doc.close()
                raise _PdfError(422, "This PDF is password-protected.", "password_required")
        total = len(doc)
        toc_chapters = _extract_toc_from_doc(doc)
    try:
        pages = []
        # Locked per page so a long upload can't hold up other users' page images.
        for index in range(total):
            with _fitz_lock:
                pages.append(_page_words(doc, index))
        return pages, toc_chapters
    finally:
        with _fitz_lock:
            doc.close()


def _read_pdf(pdf_bytes: bytes, password: str = "") -> list[tuple[list, float, float]]:
    pages, _ = _read_pdf_with_toc(pdf_bytes, password=password)
    return pages

def _parse_pdf(pdf_bytes: bytes, password: str = "") -> tuple[int, list[dict]]:
    raw_pages = _read_pdf(pdf_bytes, password=password)
    return _parse_pdf_from_raw(raw_pages)


def _parse_pdf_from_raw(raw_pages: list[tuple[list, float, float]]) -> tuple[int, list[dict]]:
    total_pages = len(raw_pages)

    pages_raw = []
    for words_raw, width, height in raw_pages:
        normalized_words = []
        for idx, w in enumerate(words_raw):
            text = clean_extracted_text(w[4])
            if not text:
                continue
            normalized_words.append({
                "x0": w[0],
                "y0": w[1],
                "x1": w[2],
                "y1": w[3],
                "text": text,
                "block": int(w[5]) if len(w) > 5 else 0,
                "line": int(w[6]) if len(w) > 6 else 0,
                "word": int(w[7]) if len(w) > 7 else idx,
            })
        normalized_words.sort(key=lambda w: (
            w["block"],
            w["line"],
            w["word"],
            round(w["y0"], 3),
            round(w["x0"], 3),
        ))
        pages_raw.append({
            "words": normalized_words,
            "width":  width,
            "height": height,
        })

    # Line-level repeated running header/footer detection (never flags isolated common words inside body text)
    def _norm_margin_line(line_txt: str) -> str:
        s = re.sub(r"[\d٠-٩]+", "#", line_txt.strip().lower())
        s = re.sub(r"\s+", " ", s).strip(" -–—·•|:/")
        return s

    page_line_maps: list[dict[tuple[int, int], list[dict]]] = []
    page_median_h: list[float] = []
    zone_line_counts: Counter = Counter()

    for pd in pages_raw:
        h = pd["height"] or 1
        by_line: dict[tuple[int, int], list[dict]] = {}
        heights = []
        for w in pd["words"]:
            wh = max(0.1, (w["y1"] or 0) - (w["y0"] or 0))
            heights.append(wh)
            by_line.setdefault((w["block"], w["line"]), []).append(w)
        heights.sort()
        med_h = heights[len(heights) // 2] if heights else 12.0
        page_line_maps.append(by_line)
        page_median_h.append(med_h)

        if total_pages >= 4:
            seen_keys: set[tuple[str, str]] = set()
            for line_words in by_line.values():
                if len(line_words) > 14:
                    continue
                y0_rel = min(w["y0"] for w in line_words) / h
                y1_rel = max(w["y1"] for w in line_words) / h
                if y0_rel < 0.068:
                    zone = "H"
                elif y1_rel > 0.932:
                    zone = "F"
                else:
                    continue
                norm = _norm_margin_line(" ".join(w["text"] for w in line_words))
                if not norm:
                    continue
                if norm == "#" and len(line_words) > 2:
                    continue
                key = (norm, zone)
                if key not in seen_keys:
                    zone_line_counts[key] += 1
                    seen_keys.add(key)

    threshold = max(3, int(round(0.5 * total_pages))) if total_pages >= 4 else 999999
    skip_line_keys = {k for k, v in zone_line_counts.items() if v >= threshold}

    pages = []
    for pd, by_line, med_h in zip(pages_raw, page_line_maps, page_median_h):
        h = pd["height"] or 1
        flagged_lines: dict[tuple[int, int], str] = {}
        for lkey, line_words in by_line.items():
            if len(line_words) > 14:
                continue
            y0_rel = min(w["y0"] for w in line_words) / h
            y1_rel = max(w["y1"] for w in line_words) / h
            if y0_rel < 0.068:
                zone = "H"
                reason = "running_header"
            elif y1_rel > 0.932:
                zone = "F"
                reason = "running_footer"
            else:
                continue
            norm = _norm_margin_line(" ".join(w["text"] for w in line_words))
            if (norm, zone) in skip_line_keys:
                if norm == "#" and len(line_words) <= 2:
                    flagged_lines[lkey] = "page_number"
                else:
                    flagged_lines[lkey] = reason

        words = []
        for w in pd["words"]:
            lkey = (w["block"], w["line"])
            reason = flagged_lines.get(lkey, "")
            wh = max(0.1, (w["y1"] or 0) - (w["y0"] or 0))
            words.append({
                **w,
                "skip": bool(reason),
                "skip_reason": reason,
                "font_ratio": round(wh / med_h, 2) if med_h else 1.0,
            })
        text = join_extracted_tokens([w["text"] for w in words if not w["skip"]])
        pages.append({"text": text, "words": words,
                      "width": pd["width"], "height": pd["height"]})
    return total_pages, pages

def _parse_and_encode(pdf_bytes: bytes, doc_id: str, password: str = "") -> tuple[list[dict], list[dict], bytes]:
    """Encodes here, page by page: FastAPI would encode a large result on the event loop."""
    raw_pages, toc_chapters = _read_pdf_with_toc(pdf_bytes, password=password)
    total_pages, pages = _parse_pdf_from_raw(raw_pages)
    chapters = toc_chapters or _infer_chapters_from_pages(pages)
    word_count = sum(len(p["words"]) for p in pages)
    encoded = ",".join(json.dumps(page, ensure_ascii=False, separators=(",", ":")) for page in pages)
    chapters_json = json.dumps(chapters, ensure_ascii=False, separators=(",", ":"))
    return pages, chapters, f'{{"doc_id":"{doc_id}","total_pages":{total_pages},"word_count":{word_count},"chapters":{chapters_json},"pages":[{encoded}]}}'.encode("utf-8")

def _render_page_image(entry: dict, page_num: int, scale: float, prefer_fast: bool = False) -> tuple[bytes, str] | None:
    doc = entry.get("doc")
    if doc is None or getattr(doc, "is_closed", False):
        doc = fitz.open(stream=entry["bytes"], filetype="pdf")
        password = entry.get("password", "")
        if doc.needs_pass and password:
            doc.authenticate(password)
        entry["doc"] = doc
    if page_num < 1 or page_num > len(doc):
        return None
    pix = doc[page_num - 1].get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    if prefer_fast:
        try:
            return pix.tobytes("jpeg", jpg_quality=88), "image/jpeg"
        except Exception:
            pass
    return pix.tobytes("png"), "image/png"

@app.post("/extract")
async def extract_pdf(request: Request, background_tasks: BackgroundTasks,
                      file: UploadFile = File(...), password: str = Form(""),
                      authorization: str | None = Header(None)):
    pdf_bytes = await file.read()
    if len(pdf_bytes) > MAX_PDF_BYTES:
        mb = MAX_PDF_BYTES // (1024 * 1024)
        return JSONResponse({"error": f"PDF file is too large (max {mb} MB).", "code": "file_too_large"}, status_code=413)
    if not pdf_bytes:
        return JSONResponse({"error": "The uploaded file is empty.", "code": "empty_file"}, status_code=400)
    doc_id = hashlib.sha256(pdf_bytes).hexdigest()
    # Bind this upload to the caller's private session. Mint a session id on
    # first upload; only this session may later render the PDF's page images.
    existing_sid = _client_sid(request)
    sid = existing_sid or uuid.uuid4().hex
    try:
        pages, chapters, body = await anyio.to_thread.run_sync(_parse_and_encode, pdf_bytes, doc_id, password)
    except _PdfError as err:
        return JSONResponse({"error": err.message, "code": err.code}, status_code=err.status)
    remember_pdf_for_render(doc_id, pdf_bytes, sid, password=password)
    try:
        owner_key, _ = _workspace_owner(request, authorization, mint=False)
        effective_owner = owner_key or (f"s:{sid}" if not DESKTOP else "local")
        if chapters:
            auth.save_doc_chapters(effective_owner, doc_id, chapters)
        if pages:
            auth.save_doc_pages_text(effective_owner, doc_id, pages)
        # Persist PDF binary + library metadata for signed-in accounts (survives logout/login & cross-device!)
        if effective_owner.startswith("u:"):
            uid = int(effective_owner.removeprefix("u:"))
            safe_name = os.path.basename((file.filename or "document.pdf").strip()) or "document.pdf"
            auth.save_user_pdf_file(uid, doc_id, pdf_bytes)
            auth.save_user_doc(uid, doc_id, safe_name, len(pages), len(pdf_bytes))
    except Exception:
        pass

    if PREWARM_PARAGRAPHS > 0:
        background_tasks.add_task(_prewarm_document, pages, _saved_voice(authorization))
    response = Response(content=body, media_type="application/json")
    if not existing_sid:
        _set_sid_cookie(response, request, sid)
    return response

@app.get("/page-image/{doc_id}/{page_num}")
def page_image(doc_id: str, page_num: int, request: Request, scale: float = 1.6):
    if not re.fullmatch(r"[0-9a-f]{64}", doc_id or ""):
        raise HTTPException(status_code=404, detail="Unknown PDF")

    # Private rendering: serve page images only to the session that uploaded
    # this PDF (cookie set by /extract). Other users get 404 even with a valid
    # doc_id. <img> requests can't carry the JWT header, so ownership is by cookie.
    sid = _client_sid(request)
    cached_entry = cached_pdf_for_render(doc_id, sid)
    if cached_entry is None:
        raise HTTPException(status_code=404, detail="PDF render cache expired; reload the PDF")

    try:
        scale = float(scale or 1.6)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid scale")
    scale = max(_MIN_RENDER_SCALE, min(scale, _MAX_RENDER_SCALE))
    prefer_fast = "image/jpeg" in (request.headers.get("accept") or "").lower() or "image/webp" in (request.headers.get("accept") or "").lower()
    with _fitz_lock:
        rendered = _render_page_image(cached_entry, page_num, scale, prefer_fast=prefer_fast)
    if rendered is None:
        raise HTTPException(status_code=404, detail="Page not found")
    img_bytes, media_type = rendered
    return Response(
        content=img_bytes,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=600", "Vary": "Accept"},
    )

class _Rejected(Exception):
    def __init__(self, status: int, message: str, retry_after: int = 0):
        self.status = status
        self.message = message
        self.retry_after = retry_after


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError):
    if request.url.path in _SYNTH_PATHS:
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
        return JSONResponse({"error": f"Invalid request: {field} {first.get('msg', '')}".strip()},
                            status_code=422)
    return await request_validation_exception_handler(request, exc)


def _voice_is_known(voice: str, engine: str, owner: str | None = None) -> bool:
    if not voice:
        return True
    if engine == "kokoro":
        return voice in {vid for _, vid, _ in kokoro_voice.VOICES}
    if engine == "azure":
        return voice in {name for name, _, _ in azure_voice.ARABIC_VOICES}
    if engine == "tinyvoca":
        return voice in tinyvoca_voice.voice_names()
    if engine == "voice_clone":
        return voice in voice_clone.voice_names(owner=owner)
    return voice in _piper_voice_names()


def _piper_voice_names() -> list[str]:
    try:
        return sorted(f[:-5] for f in os.listdir(MODELS_DIR) if f.endswith(".onnx"))
    except OSError:
        return []


def _check_request(raw_text: str, voice: str, raw_engine: str, owner: str | None = None) -> tuple[str, str, str, str]:
    """Validate one synthesis request; returns (text, voice, engine, cache key)."""
    engine = (raw_engine or "piper").lower()
    if engine not in ENGINES:
        raise _Rejected(422, f"Unknown engine: {engine}")
    text = _BIDI_CONTROL_RE.sub("", normalize_arabic_text(raw_text or "")).strip()
    if not text:
        raise _Rejected(400, "No text")
    if len(text) > SYNTH_MAX_CHARS:
        raise _Rejected(422, f"Text too long (max {SYNTH_MAX_CHARS} characters)")
    key = cache_key(text, voice, engine, owner=owner)
    # Azure neural TTS bills per character — refuse unless explicitly
    # enabled (AZURE_TTS_ENABLED=1), so it can never be hit by accident.
    if engine == "azure" and not azure_voice.is_available() and not os.path.exists(cached_path(key)):
        raise _Rejected(403, "Azure TTS is disabled. Set AZURE_TTS_ENABLED=1 to enable paid Azure voices.")
    if engine == "voice_clone":
        if voice and voice not in voice_clone.voice_names(owner=owner):
            raise _Rejected(422, f"Unknown voice: {voice}")
    elif not _voice_is_known(voice, engine):
        raise _Rejected(422, f"Unknown voice: {voice}")
    if engine == "tinyvoca" and not tinyvoca_voice.is_available() and not os.path.exists(cached_path(key)):
        raise _Rejected(503, "The tiny-voca voice is not installed on this server.")
    if engine == "voice_clone" and not os.path.exists(cached_path(key)):
        if not voice_clone.is_available():
            raise _Rejected(503, "Voice cloning engine is not available on this server.")
        if voice_clone.resolve_profile_for_voice(voice, owner=owner) is None:
            raise _Rejected(404, "No voice profile found. Create a voice profile first.")
    return text, voice, engine, key


def _client_ip(request: Request) -> str:
    # The ingress appends the address it saw, so only the last entry is trustworthy.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.rsplit(",", 1)[-1].strip()
    return request.client.host if request.client else ""


def _charge(client: str, text: str, engine: str, key: str) -> None:
    """Spend the client's budget on audio that has to be generated; cache hits are free."""
    if os.path.exists(cached_path(key)):
        return
    wait = (_azure_limit if engine == "azure" else _synth_limit).take(client, len(text))
    if wait > 0:
        raise _Rejected(429, "Too many synthesis requests", retry_after=math.ceil(wait))


async def _ensure_cached(text: str, voice: str, engine: str, key: str, priority: int, owner: str | None = None) -> bool:
    """Make sure `key` is in the cache. Returns True if it was already there."""
    dest = cached_path(key)
    if os.path.exists(dest):
        pipeline.touch(dest)
        return True
    payload = (text, voice, engine, owner) if engine == "voice_clone" else (text, voice, engine)
    await _scheduler.run(key, payload, priority)
    return False


@app.post("/synthesize")
async def synthesize(req: SynthRequest, request: Request, authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    try:
        text, voice, engine, key = _check_request(req.text, req.voice, req.engine, owner=owner)
        _charge(_client_ip(request), text, engine, key)
    except _Rejected as r:
        headers = {"Retry-After": str(r.retry_after)} if r.retry_after else None
        return JSONResponse({"error": r.message}, status_code=r.status, headers=headers)

    try:
        await _ensure_cached(text, voice, engine, key, pipeline.PRIORITY_PLAYBACK, owner=owner)
    except pipeline.SynthTimeout:
        return JSONResponse({"error": f"{engine} synthesis timed out"}, status_code=503)
    except Exception as e:
        return JSONResponse({"error": f"{engine} synthesis failed: {e}"}, status_code=503)
    return FileResponse(cached_path(key), media_type="audio/wav")


async def _chunk_result(chunk: SynthChunk, priority: int, client: str, owner: str | None = None) -> dict:
    try:
        text, voice, engine, key = _check_request(chunk.text, chunk.voice, chunk.engine, owner=owner)
        _charge(client, text, engine, key)
        cached = await _ensure_cached(text, voice, engine, key, priority, owner=owner)
    except _Rejected as r:
        line = {"id": chunk.id, "status": "error", "error": r.message, "code": r.status}
        return {**line, "retry_after": r.retry_after} if r.retry_after else line
    except pipeline.SynthTimeout:
        return {"id": chunk.id, "status": "error", "error": "synthesis timed out", "code": 503}
    except Exception as e:
        return {"id": chunk.id, "status": "error", "error": f"synthesis failed: {e}", "code": 503}

    dest = cached_path(key)
    window = pipeline.load_window(dest)
    if window is None:   # audio cached before windows were stored alongside it
        window = await anyio.to_thread.run_sync(pipeline.store_window, dest)
    return {"id": chunk.id, "status": "ok", "audio": f"/audio/{key}",
            "window": window, "cached": cached}


@app.post("/synthesize/chunks")
async def synthesize_chunks(req: SynthChunksRequest, request: Request, authorization: str | None = Header(None)):
    if not 1 <= len(req.chunks) <= SYNTH_MAX_CHUNKS:
        return JSONResponse({"error": f"Send between 1 and {SYNTH_MAX_CHUNKS} chunks"}, status_code=422)

    priority = pipeline.PRIORITY_PLAYBACK if req.foreground else pipeline.PRIORITY_PREFETCH
    client = _client_ip(request)
    owner, _ = _voice_owner(request, authorization, mint=False)

    async def lines():
        # Cancelling these on disconnect releases their scheduler jobs, which
        # is what stops work nobody is waiting for any more.
        tasks = [asyncio.create_task(_chunk_result(c, priority, client, owner=owner)) for c in req.chunks]
        try:
            for finished in asyncio.as_completed(tasks):
                yield json.dumps(await finished, ensure_ascii=False) + "\n"
            yield json.dumps({"done": True}) + "\n"
        finally:
            for task in tasks:
                task.cancel()

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@app.get("/audio/{key}")
def cached_audio(key: str):
    path = cached_path(key)
    if not _CACHE_KEY_RE.fullmatch(key) or not os.path.exists(path):
        return JSONResponse({"error": "Audio not found"}, status_code=404)
    pipeline.touch(path)
    return FileResponse(path, media_type="audio/wav")


# ── Document prewarm ──────────────────────────────────────────────────────────

def _saved_voice(authorization: str | None) -> tuple[str, str] | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    payload = auth.verify_app_token(authorization[7:])
    if payload is None:
        return None
    prefs = auth.get_preferences(int(payload["sub"]))
    return (prefs["voice"], prefs["engine"]) if prefs.get("voice") else None


def _prewarm_voice(text: str, saved: tuple[str, str] | None) -> tuple[str, str] | None:
    """Saved preference if any, else what the client's auto mode would choose."""
    if saved:
        # Prewarmed audio may never be played, so never spend money on it.
        return None if saved[1] == "azure" else saved
    voice = _piper_voice_for(text)
    return None if voice is None else (voice, "piper")


def _piper_voice_for(text: str) -> str | None:
    """The Piper voice the client's auto mode would choose for `text`."""
    voices = _piper_voice_names()
    if not voices:
        return None
    lang = pipeline.detect_text_lang(text)
    matching = [v for v in voices if v.lower().startswith((lang + "_", lang + "-"))]
    return (matching or voices)[0]


async def _prewarm_document(pages: list[dict], saved: tuple[str, str] | None) -> None:
    for words in pipeline.first_paragraphs(pages, PREWARM_PARAGRAPHS):
        choice = _prewarm_voice(pipeline._join_words(words), saved)
        if choice is None:
            return
        for chunk_text in pipeline.split_paragraph(words):
            try:
                text, voice, engine, key = _check_request(chunk_text, *choice)
                await _ensure_cached(text, voice, engine, key, pipeline.PRIORITY_PREWARM)
            except Exception as e:
                log.warning("Prewarm skipped a chunk: %s", getattr(e, "message", e) or type(e).__name__)


# ── Local Voice Clone Studio Routes ───────────────────────────────────────────


class VoiceCloneSettingsRequest(BaseModel):
    name: str | None = None
    settings: dict = {}


class VoiceClonePreviewRequest(BaseModel):
    text: str
    voice: str = ""
    overrides: dict = {}


class VoiceCloneDuplicateRequest(BaseModel):
    name: str = ""


class VoiceCloneExportRequest(BaseModel):
    voice: str = ""
    format: str = "mp3"
    lines: list[dict] = []


@app.get("/voice-studio")
def voice_studio_page():
    with open("voice_studio.html", "r", encoding="utf-8") as f:
        html = f.read().replace("__MNFZ_MODE__", "desktop" if DESKTOP else "cloud")
    return HTMLResponse(html, headers={"Cache-Control": "no-store, max-age=0"})


def _voice_clone_state_payload(owner: str | None = None) -> dict:
    avail = voice_clone.availability()
    profiles = [voice_clone.public_profile_view(p, owner=owner) for p in voice_clone.list_profiles(owner=owner)]
    active = voice_clone.get_active_profile(owner=owner)
    return {
        "available": avail["available"],
        "missing": avail["missing"],
        "has_local_rayis_preset": avail["has_local_rayis_preset"] if DESKTOP else False,
        "profiles": profiles,
        "active_profile_id": active["id"] if active else None,
        "active_profile": voice_clone.public_profile_view(active, owner=owner) if active else None,
        "defaults": voice_clone.DEFAULT_SETTINGS,
        "tone_presets": voice_clone.TONE_PRESETS,
        "calibration_scripts": voice_clone.CALIBRATION_SCRIPTS,
    }


@app.get("/voice-clone/state")
def get_voice_clone_state(request: Request, authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    return _voice_clone_state_payload(owner=owner)


@app.post("/voice-clone/warm")
def warm_voice_clone_endpoint(request: Request, authorization: str | None = Header(None)):
    """Fire-and-forget: wake the cloud GPU worker only if the caller owns a profile."""
    owner, _ = _voice_owner(request, authorization, mint=False)
    if not DESKTOP and not voice_clone.list_profiles(owner=owner):
        return {"ok": True}
    try:
        voice_clone.warm_remote()
    except Exception as e:  # never fail the UI over a warm-up
        log.warning("voice-clone warm_remote skipped: %s", e)
    return {"ok": True}


@app.post("/voice-clone/enroll")
async def enroll_voice_clone(
    request: Request,
    audio: UploadFile = File(...),
    name: str = Form("My Voice"),
    ref_text: str = Form(...),
    script_id: str = Form("storyteller_en"),
    replace_profile_id: str = Form(""),
    consent: str = Form("true"),
    authorization: str | None = Header(None),
):
    if str(consent).strip().lower() in ("false", "0", "no", ""):
        return JSONResponse({"error": "You must confirm you have permission to clone this voice."}, status_code=400)
    wait = _synth_limit.take(_client_ip(request), 1500)
    if wait > 0:
        return JSONResponse(
            {"error": "Too many voice requests. Please wait a moment."},
            status_code=429,
            headers={"Retry-After": str(math.ceil(wait))},
        )
    owner, new_sid = _voice_owner(request, authorization, mint=True)
    raw_bytes = await audio.read()
    try:
        prof = await anyio.to_thread.run_sync(
            voice_clone.enroll_voice,
            raw_bytes,
            audio.filename or "recording.webm",
            name,
            ref_text,
            script_id,
            replace_profile_id.strip() or None,
            owner,
        )
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    resp = JSONResponse({
        "ok": True,
        "profile": voice_clone.public_profile_view(prof, owner=owner),
        "state": _voice_clone_state_payload(owner=owner),
    })
    if new_sid:
        _set_sid_cookie(resp, request, new_sid)
    return resp


@app.post("/voice-clone/import-rayis")
async def import_rayis_local_voice():
    if os.environ.get("MNFZ_MODAL_GPU_VOICE") == "1" or not DESKTOP:
        raise HTTPException(status_code=404, detail="Not available")
    try:
        prof = await anyio.to_thread.run_sync(voice_clone.import_local_rayis_voice)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {
        "ok": True,
        "profile": voice_clone.public_profile_view(prof),
        "state": _voice_clone_state_payload(),
    }


@app.post("/voice-clone/activate/{profile_id}")
def activate_voice_clone_profile(profile_id: str, request: Request, authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    try:
        prof = voice_clone.set_active_profile(profile_id, owner=owner)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    return {
        "ok": True,
        "profile": voice_clone.public_profile_view(prof, owner=owner),
        "state": _voice_clone_state_payload(owner=owner),
    }


@app.put("/voice-clone/profiles/{profile_id}/settings")
def update_voice_clone_settings(profile_id: str, req: VoiceCloneSettingsRequest,
                                request: Request, authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    try:
        patch = {"settings": req.settings}
        if req.name is not None:
            patch["name"] = req.name
        prof = voice_clone.update_profile_settings(profile_id, patch, owner=owner)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {
        "ok": True,
        "profile": voice_clone.public_profile_view(prof, owner=owner),
        "state": _voice_clone_state_payload(owner=owner),
    }


@app.delete("/voice-clone/profiles/{profile_id}")
def remove_voice_clone_profile(profile_id: str, request: Request, authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    voice_clone.delete_profile(profile_id, owner=owner)
    return {"ok": True, "state": _voice_clone_state_payload(owner=owner)}


@app.get("/voice-clone/profiles/{profile_id}/ref-audio")
def serve_voice_clone_ref_audio(profile_id: str, request: Request, authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    prof = voice_clone.load_profile(profile_id, owner=owner)
    if not prof or not os.path.isfile(prof["ref_wav"]):
        raise HTTPException(status_code=404, detail="Reference audio not found")
    return FileResponse(prof["ref_wav"], media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.post("/voice-clone/preview-line")
async def preview_voice_clone_line(req: VoiceClonePreviewRequest, request: Request,
                                   authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    wait = _synth_limit.take(_client_ip(request), max(100, len(req.text or "") * 4))
    if wait > 0:
        return JSONResponse(
            {"error": "Too many preview requests. Please wait a moment."},
            status_code=429,
            headers={"Retry-After": str(math.ceil(wait))},
        )
    try:
        meta = await anyio.to_thread.run_sync(
            voice_clone.preview_sentence, req.text, req.voice, req.overrides, owner
        )
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {"ok": True, **meta}


@app.post("/voice-clone/profiles/{profile_id}/duplicate")
def duplicate_voice_clone_profile(profile_id: str, req: VoiceCloneDuplicateRequest,
                                  request: Request, authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    try:
        prof = voice_clone.duplicate_profile(profile_id, req.name or None, owner=owner)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {
        "ok": True,
        "profile": voice_clone.public_profile_view(prof, owner=owner),
        "state": _voice_clone_state_payload(owner=owner),
    }


@app.post("/voice-clone/export")
async def export_voice_clone_script(req: VoiceCloneExportRequest, request: Request,
                                    authorization: str | None = Header(None)):
    owner, _ = _voice_owner(request, authorization, mint=False)
    total_chars = sum(len(str(line.get("text", ""))) for line in (req.lines or []))
    wait = _synth_limit.take(_client_ip(request), max(200, total_chars * 4))
    if wait > 0:
        return JSONResponse(
            {"error": "Too many export requests. Please wait a moment."},
            status_code=429,
            headers={"Retry-After": str(math.ceil(wait))},
        )
    try:
        out_path = await anyio.to_thread.run_sync(
            voice_clone.export_studio_script, req.voice, req.lines, req.format, owner
        )
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {
        "ok": True,
        "filename": out_path.name,
        "download_url": f"/voice-clone/exports/{out_path.name}",
    }


@app.get("/voice-clone/exports/{filename}")
def serve_voice_clone_export(filename: str, request: Request, authorization: str | None = Header(None)):
    if not re.fullmatch(r"mnfz_voice_[0-9]+_[0-9a-f]{6}\.(?:mp3|wav)", filename or ""):
        raise HTTPException(status_code=404, detail="Export not found")
    owner, _ = _voice_owner(request, authorization, mint=False)
    target = voice_clone._exports_dir(owner) / filename
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Export not found")
    media = "audio/mpeg" if filename.endswith(".mp3") else "audio/wav"
    return FileResponse(
        str(target),
        media_type=media,
        filename=filename,
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/voice-clone/previews/{filename}")
def serve_voice_clone_preview(filename: str, request: Request, authorization: str | None = Header(None)):
    if not re.fullmatch(r"preview_[0-9a-f]{20}\.wav", filename or ""):
        raise HTTPException(status_code=404, detail="Preview not found")
    owner, _ = _voice_owner(request, authorization, mint=False)
    target = voice_clone._previews_dir(owner) / filename
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Preview not found")
    return FileResponse(str(target), media_type="audio/wav", headers={"Cache-Control": "no-cache"})


# ── Offline-First Socratic Study Buddy Routes ─────────────────────────────────


class StudyBuddyChatRequest(BaseModel):
    provider: str = "builtin_guide"
    tier: str = "lite"
    model: str = ""
    api_key: str = ""
    base_url: str = ""
    lang: str = "en"
    history: list[dict] = []
    context: dict = {}


class StudyBuddyDownloadRequest(BaseModel):
    tier: str = "lite"


class StudyBuddyCreateLayerRequest(BaseModel):
    prompt: str = ""
    provider: str = "builtin_guide"
    tier: str = "lite"
    model: str = ""
    api_key: str = ""
    base_url: str = ""
    lang: str = "en"


@app.get("/study-buddy/status")
def study_buddy_status():
    return study_buddy.offline_status()


@app.post("/study-buddy/chat")
async def study_buddy_chat(req: StudyBuddyChatRequest, request: Request):
    wait = _synth_limit.take(_client_ip(request), 250)
    if wait > 0:
        return JSONResponse(
            {"error": "Too many Study Buddy requests. Please wait a moment."},
            status_code=429,
            headers={"Retry-After": str(math.ceil(wait))},
        )
    try:
        res = await anyio.to_thread.run_sync(
            lambda: study_buddy.chat(
                provider=req.provider,
                tier=req.tier,
                model=req.model,
                api_key=req.api_key,
                base_url=req.base_url,
                lang=req.lang,
                history=req.history,
                context=req.context,
            )
        )
        return res
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)


@app.post("/study-buddy/create-layer")
async def study_buddy_create_layer(req: StudyBuddyCreateLayerRequest, request: Request):
    wait = _synth_limit.take(_client_ip(request), 120)
    if wait > 0:
        return JSONResponse(
            {"error": "Too many requests. Please wait a moment."},
            status_code=429,
            headers={"Retry-After": str(math.ceil(wait))},
        )
    try:
        res = await anyio.to_thread.run_sync(
            lambda: study_buddy.create_ai_layer(
                prompt=req.prompt,
                provider=req.provider,
                tier=req.tier,
                model=req.model,
                api_key=req.api_key,
                base_url=req.base_url,
                lang=req.lang,
            )
        )
        return res
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)


@app.post("/study-buddy/offline/download")
def study_buddy_offline_download(req: StudyBuddyDownloadRequest):
    if os.environ.get("MNFZ_MODAL_GPU_VOICE") == "1":
        return JSONResponse(
            {"error": "Offline GGUF downloads are available in the Mnfz Desktop app (Mac & Windows)."},
            status_code=400,
        )
    try:
        return study_buddy.start_offline_download(req.tier)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@app.delete("/study-buddy/offline/models/{tier_id}")
def study_buddy_offline_delete(tier_id: str):
    if os.environ.get("MNFZ_MODAL_GPU_VOICE") == "1":
        return JSONResponse({"error": "Not available on cloud server."}, status_code=400)
    try:
        study_buddy.delete_offline_model(tier_id)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {"ok": True, "status": study_buddy.offline_status()}

