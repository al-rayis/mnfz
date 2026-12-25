"""
Local Voice Clone engine for Mnfz (SimpleTTS).

Runs Qwen3-TTS 0.6B 4-bit locally on Apple Silicon via a persistent MLX worker
subprocess (~/.local/share/rayis-voice/venv) and FFmpeg DSP. Stores user voice
profiles locally in `voice_clones/` so recordings never leave the device.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import wave
from pathlib import Path

import numpy as np

log = logging.getLogger("uvicorn.error")

HERE = Path(__file__).resolve().parent
VOICE_ROOT = (Path(os.environ["MNFZ_DATA_DIR"]) if os.environ.get("MNFZ_DESKTOP") == "1"
              else Path.home() / ".local/share/rayis-voice")
MLX_PYTHON = Path(os.environ.get("RAYIS_VOICE_PYTHON", str(VOICE_ROOT / "venv/bin/python")))
MODEL_DIR = Path(os.environ.get("QWEN_TTS_MODEL_DIR", str(VOICE_ROOT / "qwen")))
RAYIS_SAVED_REF = VOICE_ROOT / "ref.wav"
RAYIS_SAVED_TEXT = (
    "Video to, like, focus on this, and show like an infograph on top of me about its ingredients."
)

WORKER_SCRIPT = HERE / "voice_clone_worker.py"
CLONES_DIR = Path(os.environ.get("MNFZ_VOICE_CLONES_DIR", str(HERE / "voice_clones")))
PROFILES_DIR = CLONES_DIR / "profiles"
PREVIEWS_DIR = CLONES_DIR / "previews"
STATE_FILE = CLONES_DIR / "state.json"
MAX_ENROLL_BYTES = 25 * 1024 * 1024  # 25 MB max audio upload

for _d in (PROFILES_DIR, PREVIEWS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _owner_root(owner: str | None = None) -> Path:
    """Return the storage root for a voice-clone owner namespace.
    Desktop / local mode passes owner=None (uses CLONES_DIR directly).
    Cloud mode passes a per-user or per-session owner id so users never see
    each other's voice recordings or profiles."""
    if not owner:
        return CLONES_DIR
    safe = re.sub(r"[^a-zA-Z0-9_-]", "", owner)
    if not safe:
        raise ValueError("Invalid owner id")
    return CLONES_DIR / "owners" / safe


def _profiles_dir(owner: str | None = None) -> Path:
    return PROFILES_DIR if not owner else _owner_root(owner) / "profiles"


def _previews_dir(owner: str | None = None) -> Path:
    return PREVIEWS_DIR if not owner else _owner_root(owner) / "previews"


def _exports_dir(owner: str | None = None) -> Path:
    return _owner_root(owner) / "exports"


def _state_file(owner: str | None = None) -> Path:
    return STATE_FILE if not owner else _owner_root(owner) / "state.json"

SETUP_VOICE_ID = "__setup_clone__"

DEFAULT_SETTINGS = {
    "tone_preset": "natural",
    "speed": 1.00,
    "pitch_semitones": 0.0,
    "warmth_db": 0.0,
    "presence_db": 0.0,
    "gain_db": 0.0,
    "pause_after": 0.24,
    "temperature": 0.68,
    "top_p": 0.93,
    "top_k": 40,
    "repetition_penalty": 1.05,
    "max_tokens": 280,
    "seed": 38,
    "lang_code": "auto",
    "auto_clean_sibilant": True,
    "trim_start_ms": 0,
    "trim_end_ms": 0,
}

TONE_PRESETS = {
    "natural": {
        "label_ar": "طبيعي ومتوازن",
        "label_en": "Natural",
        "pitch_semitones": 0.0,
        "warmth_db": 0.0,
        "presence_db": 0.0,
        "speed": 1.00,
        "temperature": 0.68,
    },
    "warm": {
        "label_ar": "راوٍ دافئ للكتب",
        "label_en": "Warm Storyteller",
        "pitch_semitones": -0.4,
        "warmth_db": 3.0,
        "presence_db": 0.5,
        "speed": 0.96,
        "temperature": 0.72,
    },
    "broadcast": {
        "label_ar": "إذاعي واضح",
        "label_en": "Crisp Broadcast",
        "pitch_semitones": 0.0,
        "warmth_db": 2.0,
        "presence_db": 3.2,
        "speed": 1.03,
        "temperature": 0.62,
    },
    "calm": {
        "label_ar": "هادئ وتأملي",
        "label_en": "Calm & Reflective",
        "pitch_semitones": -0.6,
        "warmth_db": 2.2,
        "presence_db": -1.0,
        "speed": 0.92,
        "temperature": 0.58,
    },
    "energetic": {
        "label_ar": "حيوي وسريع البديهة",
        "label_en": "Energetic",
        "pitch_semitones": 0.4,
        "warmth_db": 0.5,
        "presence_db": 2.5,
        "speed": 1.08,
        "temperature": 0.78,
    },
    "deep": {
        "label_ar": "عميق ورخيم",
        "label_en": "Deep Resonance",
        "pitch_semitones": -1.3,
        "warmth_db": 3.5,
        "presence_db": 1.0,
        "speed": 0.97,
        "temperature": 0.65,
    },
}

# Phonetically balanced ~10-14s scripts ending on voiced sonorants (no trailing 's' sibilant leak)
CALIBRATION_SCRIPTS = [
    {
        "id": "storyteller_en",
        "title_ar": "نص السرد الطبيعي (موصى به — ١٢ ثانية)",
        "title_en": "Balanced Storyteller (Recommended · ~12s)",
        "hint_ar": "اقرأ بنبرتك الطبيعية المعتادة وبسرعة مريحة؛ صُمِّم هذا النص لالتقاط دفء الصوت ومخارج الحروف والإيقاع.",
        "hint_en": "Read aloud at a relaxed, natural pace. Crafted to capture warm vowels, rhythm, and vocal timbre.",
        "lang": "en",
        "text": (
            "Every good book opens a quiet window into another world, carrying warm ideas, "
            "clear rhythm, and honest human emotion that stays bright in our memory."
        ),
    },
    {
        "id": "academic_en",
        "title_ar": "نص القراءة المعرفية الهادئة (١٢ ثانية)",
        "title_en": "Clear Non-Fiction Reader (~12s)",
        "hint_ar": "مثالي لقراءة الفصول العلمية والمقالات والكتب الفكرية بنبرة واضحة ومتزنة.",
        "hint_en": "Ideal for chapters, essays, and non-fiction books with clear, steady articulation.",
        "lang": "en",
        "text": (
            "When we read slowly and listen with care, complex concepts become much easier "
            "to follow, turning pages of raw information into real understanding."
        ),
    },
    {
        "id": "arabic_warm",
        "title_ar": "نص البصمة العربية المتوازنة (١٢ ثانية)",
        "title_en": "Arabic Vocal Calibration (~12s)",
        "hint_ar": "اقرأ بهدوء ووضوح لالتقاط بصمة صوتك وإيقاعك الطبيعي في القراءة.",
        "hint_en": "Read calmly and clearly to capture your natural Arabic reading cadence.",
        "lang": "ar",
        "text": (
            "القراءة المسموعة تمنح الكلمات روحاً دافئة وإيقاعاً واضحاً، "
            "فتقترب المعاني من القلب والعقل في هدوء وانسجام جميل."
        ),
    },
]

_state_lock = threading.Lock()
_worker_lock = threading.Lock()
_worker_proc: subprocess.Popen | None = None


def availability() -> dict:
    if os.environ.get("MNFZ_MODAL_GPU_VOICE") == "1":
        missing = [] if shutil.which("ffmpeg") else ["ffmpeg"]
        return {
            "available": len(missing) == 0,
            "missing": missing,
            "has_local_rayis_preset": RAYIS_SAVED_REF.exists(),
            "backend": "modal_cuda",
        }
    missing = []
    if not MLX_PYTHON.exists():
        missing.append(f"Voice runtime ({MLX_PYTHON})")
    if not MODEL_DIR.exists():
        missing.append(f"Qwen3-TTS model ({MODEL_DIR})")
    if not shutil.which("ffmpeg"):
        missing.append("ffmpeg")
    return {
        "available": len(missing) == 0,
        "missing": missing,
        "has_local_rayis_preset": RAYIS_SAVED_REF.exists(),
        "backend": "local_onnx" if sys.platform == "win32" else "local_mlx",
    }


def is_available() -> bool:
    return availability()["available"]


def _read_state(owner: str | None = None) -> dict:
    sf = _state_file(owner)
    if not sf.exists():
        return {"active_profile_id": None}
    try:
        return json.loads(sf.read_text(encoding="utf-8"))
    except Exception:
        return {"active_profile_id": None}


def _write_state(data: dict, owner: str | None = None) -> None:
    sf = _state_file(owner)
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _profile_dir(pid: str, owner: str | None = None) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "", pid or "")
    if not safe:
        raise ValueError("Invalid profile id")
    return _profiles_dir(owner) / safe


def load_profile(pid: str, owner: str | None = None) -> dict | None:
    try:
        pdir = _profile_dir(pid, owner=owner)
    except ValueError:
        return None
    meta_path = pdir / "profile.json"
    ref_path = pdir / "ref.wav"
    if not meta_path.exists() or not ref_path.exists():
        return None
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        data["settings"] = {**DEFAULT_SETTINGS, **(data.get("settings") or {})}
        data["ref_wav"] = str(ref_path)
        return data
    except Exception:
        return None


def save_profile(profile: dict, owner: str | None = None) -> dict:
    pid = profile["id"]
    pdir = _profile_dir(pid, owner=owner)
    pdir.mkdir(parents=True, exist_ok=True)
    profile["settings"] = {**DEFAULT_SETTINGS, **(profile.get("settings") or {})}
    profile["updated_at"] = time.time()
    to_store = {k: v for k, v in profile.items() if k != "ref_wav"}
    (pdir / "profile.json").write_text(
        json.dumps(to_store, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    profile["ref_wav"] = str(pdir / "ref.wav")
    return profile


def list_profiles(owner: str | None = None) -> list[dict]:
    items = []
    pdir = _profiles_dir(owner)
    if not pdir.exists():
        return items
    for sub in pdir.iterdir():
        if not sub.is_dir():
            continue
        p = load_profile(sub.name, owner=owner)
        if p:
            items.append(p)
    items.sort(key=lambda x: x.get("updated_at", 0), reverse=True)
    return items


def public_profile_view(p: dict, owner: str | None = None) -> dict:
    return {
        "id": p["id"],
        "name": p.get("name", "My Voice"),
        "ref_text": p.get("ref_text", ""),
        "script_id": p.get("script_id", "custom"),
        "duration_sec": p.get("duration_sec", 0),
        "peaks": p.get("peaks", []),
        "created_at": p.get("created_at", 0),
        "updated_at": p.get("updated_at", 0),
        "settings": p.get("settings", dict(DEFAULT_SETTINGS)),
        "signature": voice_signature(p["id"], owner=owner),
        "ref_audio_url": f"/voice-clone/profiles/{p['id']}/ref-audio",
    }


def get_active_profile(owner: str | None = None) -> dict | None:
    profiles = list_profiles(owner=owner)
    if not profiles:
        return None
    st = _read_state(owner=owner)
    active_id = st.get("active_profile_id")
    if active_id:
        found = next((p for p in profiles if p["id"] == active_id), None)
        if found:
            return found
    return profiles[0]


def set_active_profile(pid: str, owner: str | None = None) -> dict:
    prof = load_profile(pid, owner=owner)
    if not prof:
        raise ValueError("Voice profile not found")
    with _state_lock:
        st = _read_state(owner=owner)
        st["active_profile_id"] = pid
        _write_state(st, owner=owner)
    return prof


def voice_names(owner: str | None = None) -> set[str]:
    names = {p["id"] for p in list_profiles(owner=owner)}
    names.add("my_voice")
    return names


def resolve_profile_for_voice(voice: str, owner: str | None = None) -> dict | None:
    if not voice or voice == "my_voice":
        return get_active_profile(owner=owner)
    return load_profile(voice, owner=owner) or get_active_profile(owner=owner)


def voice_signature(voice: str, owner: str | None = None) -> str:
    prof = resolve_profile_for_voice(voice, owner=owner)
    if not prof:
        return "uncloned"
    ref_path = Path(prof["ref_wav"])
    mtime = round(ref_path.stat().st_mtime, 3) if ref_path.exists() else 0
    payload = json.dumps(
        {"owner": owner or "", "id": prof["id"], "mtime": mtime, "settings": prof.get("settings", {})},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def list_voices(owner: str | None = None) -> list[dict]:
    """Catalog entries returned to Mnfz's `/voices` dropdown."""
    status = availability()
    if not status["available"]:
        return []

    profiles = list_profiles(owner=owner)
    entries: list[dict] = []
    if not profiles:
        entries.append(
            {
                "name": SETUP_VOICE_ID,
                "engine": "voice_clone",
                "label": "Use My Voice · Create voice profile…",
                "cloned": False,
                "setup_trigger": True,
            }
        )
    else:
        active = get_active_profile(owner=owner)
        for p in profiles:
            is_act = active and p["id"] == active["id"]
            star = " (Active)" if is_act and len(profiles) > 1 else ""
            entries.append(
                {
                    "name": p["id"],
                    "engine": "voice_clone",
                    "label": f"Use My Voice — {p.get('name', 'My Voice')}{star}",
                    "cloned": True,
                    "signature": voice_signature(p["id"], owner=owner),
                }
            )
        entries.append(
            {
                "name": SETUP_VOICE_ID,
                "engine": "voice_clone",
                "label": "+ Create New Voice Clone…",
                "cloned": False,
                "setup_trigger": True,
            }
        )
    return entries


def _wav_peaks_and_duration(wav_path: Path, bars: int = 64) -> tuple[float, list[float]]:
    with wave.open(str(wav_path), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        raw = w.readframes(n)
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    dur = round(len(samples) / max(sr, 1), 2)
    if len(samples) == 0:
        return 0.0, [0.06] * bars
    chunks = np.array_split(np.abs(samples), bars)
    vals = np.array([float(np.percentile(c, 92)) if len(c) else 0.0 for c in chunks])
    mx_v = float(np.max(vals)) or 1.0
    peaks = [round(max(0.06, min(1.0, float(v / mx_v))), 3) for v in vals]
    return dur, peaks


def enroll_voice(
    audio_bytes: bytes,
    filename: str,
    name: str,
    ref_text: str,
    script_id: str = "storyteller_en",
    replace_profile_id: str | None = None,
    owner: str | None = None,
) -> dict:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg is required to process voice recordings.")
    clean_text = " ".join((ref_text or "").strip().split())
    if len(clean_text) < 8:
        raise ValueError("Please enter the transcript spoken in the recording (at least 8 characters).")
    if not audio_bytes or len(audio_bytes) < 1000:
        raise ValueError("The audio recording is empty or too short.")
    if len(audio_bytes) > MAX_ENROLL_BYTES:
        raise ValueError("The audio file is too large (max 25 MB).")

    pid = replace_profile_id if (replace_profile_id and load_profile(replace_profile_id, owner=owner)) else f"vc_{uuid.uuid4().hex[:8]}"
    pdir = _profile_dir(pid, owner=owner)
    pdir.mkdir(parents=True, exist_ok=True)

    ext = Path(filename or "recording.webm").suffix or ".webm"
    raw_in = pdir / f"raw_upload{ext}"
    out_wav = pdir / "ref.wav"
    raw_in.write_bytes(audio_bytes)

    try:
        # Clean rumble, trim dead silence at edges, normalize cleanly to 24 kHz mono 16-bit WAV
        af = (
            "highpass=f=70,"
            "silenceremove=start_periods=1:start_silence=0.15:start_threshold=-45dB,"
            "areverse,silenceremove=start_periods=1:start_silence=0.20:start_threshold=-45dB,areverse,"
            "loudnorm=I=-18:TP=-1.5:LRA=9"
        )
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(raw_in),
                "-ac",
                "1",
                "-ar",
                "24000",
                "-af",
                af,
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            stderr=subprocess.PIPE,
            text=True,
        )
        if proc.returncode != 0 or not out_wav.exists():
            raise ValueError(f"Could not process the audio recording: {(proc.stderr or '').strip()[:200]}")
    finally:
        try:
            raw_in.unlink(missing_ok=True)
        except Exception:
            pass

    dur, peaks = _wav_peaks_and_duration(out_wav)
    if dur < 2.2:
        out_wav.unlink(missing_ok=True)
        raise ValueError(
            f"Recording is too short ({dur:.1f}s). Please record at least 6 to 15 seconds."
        )
    if dur > 32.0:
        # Keep the cleanest first 22 seconds so Qwen3-TTS ICL context stays snappy
        trimmed_wav = pdir / "ref_trimmed.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(out_wav),
                "-t",
                "22",
                "-c:a",
                "pcm_s16le",
                str(trimmed_wav),
            ],
            check=True,
        )
        trimmed_wav.replace(out_wav)
        dur, peaks = _wav_peaks_and_duration(out_wav)

    existing = load_profile(pid, owner=owner)
    now = time.time()
    profile = {
        "id": pid,
        "name": (name or "").strip() or "My Voice",
        "ref_text": clean_text,
        "script_id": script_id or "custom",
        "duration_sec": dur,
        "peaks": peaks,
        "created_at": existing["created_at"] if existing else now,
        "updated_at": now,
        "settings": existing["settings"] if existing else dict(DEFAULT_SETTINGS),
    }
    save_profile(profile, owner=owner)
    set_active_profile(pid, owner=owner)
    return profile


def import_local_rayis_voice(custom_name: str | None = None) -> dict:
    """Import ~/.local/share/rayis-voice/ref.wav locally on this Mac."""
    if not RAYIS_SAVED_REF.exists():
        raise FileNotFoundError("لم يتم العثور على البصمة المحلية المحفوظة في ~/.local/share/rayis-voice/ref.wav")
    # Allow importing once under vc_rayis_local, or creating a new named copy if requested
    pid = f"vc_{uuid.uuid4().hex[:8]}" if custom_name else "vc_rayis_local"
    pdir = _profile_dir(pid)
    pdir.mkdir(parents=True, exist_ok=True)
    out_wav = pdir / "ref.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(RAYIS_SAVED_REF),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )
    dur, peaks = _wav_peaks_and_duration(out_wav)
    existing = load_profile(pid)
    now = time.time()
    profile = {
        "id": pid,
        "name": (custom_name or "").strip() or "بصمتي المحفوظة (Rayis)",
        "ref_text": RAYIS_SAVED_TEXT,
        "script_id": "rayis_local",
        "duration_sec": dur,
        "peaks": peaks,
        "created_at": existing["created_at"] if existing else now,
        "updated_at": now,
        "settings": existing["settings"] if existing else dict(DEFAULT_SETTINGS),
    }
    save_profile(profile)
    set_active_profile(pid)
    return profile


def duplicate_profile(pid: str, new_name: str | None = None, owner: str | None = None) -> dict:
    src = load_profile(pid, owner=owner)
    if not src:
        raise ValueError("Source voice profile not found.")
    new_id = f"vc_{uuid.uuid4().hex[:8]}"
    dst_dir = _profile_dir(new_id, owner=owner)
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src["ref_wav"], dst_dir / "ref.wav")
    now = time.time()
    cloned = {
        "id": new_id,
        "name": (new_name or "").strip() or f"{src.get('name', 'My Voice')} (Copy)",
        "ref_text": src.get("ref_text", ""),
        "script_id": src.get("script_id", "custom"),
        "duration_sec": src.get("duration_sec", 0),
        "peaks": src.get("peaks", []),
        "created_at": now,
        "updated_at": now,
        "settings": dict(src.get("settings") or DEFAULT_SETTINGS),
    }
    save_profile(cloned, owner=owner)
    set_active_profile(new_id, owner=owner)
    return cloned


def export_studio_script(voice: str, lines: list[dict], fmt: str = "mp3", owner: str | None = None) -> Path:
    """Render and concatenate multiple studio lines into a mastered 48 kHz MP3 or WAV."""
    fmt = fmt.lower()
    if fmt not in ("mp3", "wav"):
        raise ValueError("Unsupported export format")
    prof = resolve_profile_for_voice(voice, owner=owner)
    if not prof:
        raise ValueError("Select a saved voice profile first.")

    base_cfg = {**DEFAULT_SETTINGS, **(prof.get("settings") or {})}
    sr = 24000
    parts: list[np.ndarray] = []
    prev_dir = _previews_dir(owner)
    prev_dir.mkdir(parents=True, exist_ok=True)

    for idx, item in enumerate(lines):
        txt = " ".join(str(item.get("text", "")).strip().split())
        if not txt:
            continue
        ov = dict(base_cfg)
        for k, v in (item.get("overrides") or {}).items():
            if v is not None and k in DEFAULT_SETTINGS:
                ov[k] = v
        if "seed" in item and item["seed"] is not None:
            ov["seed"] = int(item["seed"])

        tmp_wav = prev_dir / f"exp_seg_{uuid.uuid4().hex[:10]}.wav"
        try:
            synthesize(txt, prof["id"], str(tmp_wav), overrides=ov, owner=owner)
            with wave.open(str(tmp_wav), "rb") as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
            parts.append(pcm)
            pause_s = max(0.0, min(3.0, float(ov.get("pause_after", 0.28))))
            if idx < len(lines) - 1 and pause_s > 0:
                parts.append(np.zeros(round(pause_s * sr), dtype=np.float32))
        finally:
            tmp_wav.unlink(missing_ok=True)

    if not parts:
        raise ValueError("No lines to export.")
    parts.append(np.zeros(round(0.40 * sr), dtype=np.float32))
    full = np.concatenate(parts).astype("<f4")

    exports_dir = _exports_dir(owner)
    exports_dir.mkdir(parents=True, exist_ok=True)
    out_file = exports_dir / f"mnfz_voice_{int(time.time())}_{uuid.uuid4().hex[:6]}.{fmt}"
    codec = ["-b:a", "192k"] if fmt == "mp3" else ["-c:a", "pcm_s16le"]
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
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=8",
            "-ar",
            "48000",
            *codec,
            str(out_file),
        ],
        input=full.tobytes(),
        check=True,
    )
    return out_file


def update_profile_settings(pid: str, patch: dict, owner: str | None = None) -> dict:
    prof = load_profile(pid, owner=owner)
    if not prof:
        raise ValueError("Voice profile not found.")
    if "name" in patch and str(patch["name"]).strip():
        prof["name"] = str(patch["name"]).strip()
    inc_settings = patch.get("settings") if isinstance(patch.get("settings"), dict) else patch
    merged = {**DEFAULT_SETTINGS, **prof.get("settings", {})}
    for k in DEFAULT_SETTINGS:
        if k in inc_settings and inc_settings[k] is not None:
            merged[k] = inc_settings[k]
    prof["settings"] = merged
    save_profile(prof, owner=owner)
    set_active_profile(pid, owner=owner)
    return prof


def delete_profile(pid: str, owner: str | None = None) -> None:
    pdir = _profile_dir(pid, owner=owner)
    if pdir.exists():
        shutil.rmtree(pdir, ignore_errors=True)
    remaining = list_profiles(owner=owner)
    with _state_lock:
        _write_state({"active_profile_id": remaining[0]["id"] if remaining else None}, owner=owner)


# ── Persistent MLX Worker Subprocess Management ───────────────────────────────


def _ensure_worker_locked() -> subprocess.Popen:
    global _worker_proc
    if _worker_proc is not None and _worker_proc.poll() is None:
        return _worker_proc
    status = availability()
    if not status["available"]:
        raise RuntimeError("Local voice clone engine unavailable: " + ", ".join(status["missing"]))

    env = {
        **os.environ,
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "PYTHONUNBUFFERED": "1",
    }
    proc = subprocess.Popen(
        [str(MLX_PYTHON), "-B", "-X", "utf8", "-u", str(WORKER_SCRIPT)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=None,  # inherit server stderr for diagnostics
        text=True,
        encoding="utf-8",
        bufsize=1,
        env=env,
    )
    ready_line = proc.stdout.readline() if proc.stdout else ""
    if not ready_line:
        proc.kill()
        raise RuntimeError("Voice clone worker exited during startup.")
    msg = json.loads(ready_line)
    if not msg.get("ok"):
        proc.kill()
        raise RuntimeError(f"Voice clone worker failed: {msg.get('fatal') or msg}")
    _worker_proc = proc
    return proc


def warm() -> None:
    if not is_available() or not list_profiles():
        return
    with _worker_lock:
        _ensure_worker_locked()


def warm_remote() -> None:
    """Spawn (non-blocking) a ping on the Modal GPU worker so its container boots."""
    if os.environ.get("MNFZ_MODAL_GPU_VOICE") != "1":
        return
    import modal

    worker_cls = modal.Cls.from_name("mnfz", "Qwen3TTSWorker")
    worker_cls().ping.spawn()


def close() -> None:
    global _worker_proc
    with _worker_lock:
        proc, _worker_proc = _worker_proc, None
        if proc is not None and proc.poll() is None:
            try:
                if proc.stdin:
                    proc.stdin.write(json.dumps({"cmd": "shutdown"}) + "\n")
                    proc.stdin.flush()
                proc.wait(timeout=2.0)
            except Exception:
                proc.kill()


def synthesize(
    text: str,
    voice: str,
    output_path: str,
    should_cancel=None,
    overrides: dict | None = None,
    owner: str | None = None,
) -> dict:
    if should_cancel is not None and should_cancel():
        raise RuntimeError("Voice clone synthesis cancelled")
    prof = resolve_profile_for_voice(voice, owner=owner)
    if not prof:
        raise RuntimeError("No voice profile found. Create a voice profile first.")

    cfg = {**DEFAULT_SETTINGS, **(prof.get("settings") or {})}
    if overrides:
        for k, v in overrides.items():
            if v is not None and k in DEFAULT_SETTINGS:
                cfg[k] = v

    if os.environ.get("MNFZ_MODAL_GPU_VOICE") == "1":
        import modal

        ref_bytes = Path(prof["ref_wav"]).read_bytes()
        worker_cls = modal.Cls.from_name("mnfz", "Qwen3TTSWorker")
        res = worker_cls().synthesize.remote(
            text=text,
            ref_wav_bytes=ref_bytes,
            ref_text=prof["ref_text"],
            settings=cfg,
        )
        if not res or not res.get("ok"):
            raise RuntimeError((res or {}).get("error") or "Cloud GPU voice synthesis failed")
        Path(output_path).write_bytes(res["wav_bytes"])
        return {
            "ok": True,
            "duration_sec": res.get("duration_sec", 0.0),
            "peaks": res.get("peaks", []),
            "output_path": str(output_path),
        }

    req = {
        "cmd": "synthesize",
        "text": text,
        "ref_wav": prof["ref_wav"],
        "ref_text": prof["ref_text"],
        "output_path": str(output_path),
        "settings": cfg,
    }
    with _worker_lock:
        if should_cancel is not None and should_cancel():
            raise RuntimeError("Voice clone synthesis cancelled")
        proc = _ensure_worker_locked()
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        resp_line = proc.stdout.readline()
        if not resp_line:
            _worker_proc_dead = proc
            _worker_proc_dead.kill()
            global _worker_proc
            _worker_proc = None
            raise RuntimeError("Voice clone worker terminated unexpectedly.")
        resp = json.loads(resp_line)
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error") or "Voice clone synthesis failed")
        return resp


def preview_sentence(text: str, voice: str = "", overrides: dict | None = None, owner: str | None = None) -> dict:
    """Synthesize a custom studio test sentence and cache it under the owner's previews dir."""
    clean = " ".join((text or "").strip().split())
    if not clean:
        raise ValueError("Enter a sentence to preview.")
    prof = resolve_profile_for_voice(voice, owner=owner)
    if not prof:
        raise ValueError("Create a voice profile first.")

    cfg = {**DEFAULT_SETTINGS, **(prof.get("settings") or {})}
    if overrides:
        for k, v in overrides.items():
            if v is not None and k in DEFAULT_SETTINGS:
                cfg[k] = v

    key_payload = json.dumps(
        {
            "owner": owner or "",
            "sig": voice_signature(prof["id"], owner=owner),
            "text": clean,
            "cfg": cfg,
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(key_payload.encode("utf-8")).hexdigest()[:20]
    fname = f"preview_{digest}.wav"
    prev_dir = _previews_dir(owner)
    prev_dir.mkdir(parents=True, exist_ok=True)
    fpath = prev_dir / fname
    meta_path = prev_dir / f"preview_{digest}.json"

    if fpath.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["cached"] = True
        return meta

    res = synthesize(clean, prof["id"], str(fpath), overrides=overrides, owner=owner)
    meta = {
        "audio_url": f"/voice-clone/previews/{fname}",
        "duration_sec": res["duration_sec"],
        "peaks": res["peaks"],
        "seed": int(cfg["seed"]),
        "elapsed_sec": res.get("elapsed_sec", 0),
        "sibilant_trimmed_ms": res.get("sibilant_trimmed_ms", 0),
        "cached": False,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta
