"""Modal deployment entrypoint for Mnfz (https://mnfz.app).

Deploy with:
    modal deploy modal_app.py

Runs:
1. `web` (CPU, 2 vCPU / 2 GB RAM): FastAPI server, PDF reader, Piper EN/AR TTS,
   TinyVoca Arabic MSA, synchronized word highlighting, red pen sticky notes,
   and Voice Studio UI.
2. `Qwen3TTSWorker` (NVIDIA L4 GPU, scales to $0 when idle): Serverless CUDA
   Qwen3-TTS 0.6B zero-shot voice cloning + FFmpeg DSP.
"""

import os
import modal

# Bump BUILD_ID to force Modal to roll new containers when only mounted files change.
BUILD_ID = "2026-12-29-read-together"
RELEASE = "https://github.com/al-rayis/mnfz/releases/download/desktop-v1.0.0-preview.1"
APP_DIR = "/app"
DATA_DIR = "/data"
QWEN_MODEL_ID = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"

app = modal.App("mnfz")

data_vol = modal.Volume.from_name("mnfz-data", create_if_missing=True)

web_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "wget")
    .pip_install_from_requirements("requirements.txt")
    .run_commands(
        f"mkdir -p {APP_DIR}/models/tiny-voca-arabic-v2.1 {APP_DIR}/models/catt-ed",
        # Piper English & Arabic offline models
        f"wget -q -O {APP_DIR}/models/en_US-lessac-medium.onnx "
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        f"wget -q -O {APP_DIR}/models/en_US-lessac-medium.onnx.json "
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
        f"wget -q -O {APP_DIR}/models/ar_JO-kareem-medium.onnx "
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx",
        f"wget -q -O {APP_DIR}/models/ar_JO-kareem-medium.onnx.json "
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx.json",
        # TinyVoca Arabic v2.1 + CATT diacritizer
        f"wget -q -O {APP_DIR}/models/tiny-voca-arabic-v2.1/model.onnx "
        "https://huggingface.co/oddadmix/tiny-voca-arabic-v2.1/resolve/76286d814a7384ecd7fc0dc527034d8e6a2e2494/onnx/model.onnx",
        f"wget -q -O {APP_DIR}/models/tiny-voca-arabic-v2.1/model.json "
        "https://huggingface.co/oddadmix/tiny-voca-arabic-v2.1/resolve/76286d814a7384ecd7fc0dc527034d8e6a2e2494/onnx/model.json",
        "wget -q -O /tmp/catt-ed.zip https://github.com/abjadai/catt/releases/download/v2/ed_model_onnx.zip",
        f"python -m zipfile -e /tmp/catt-ed.zip {APP_DIR}/models/catt-ed && rm /tmp/catt-ed.zip",
    )
    .add_local_dir("third_party", remote_path=f"{APP_DIR}/third_party")
    .add_local_dir("static", remote_path=f"{APP_DIR}/static")
    .add_local_dir("chrome-extension", remote_path=f"{APP_DIR}/chrome-extension")
    .add_local_dir("hermes-skill", remote_path=f"{APP_DIR}/hermes-skill")
    .add_local_file("app.py", remote_path=f"{APP_DIR}/app.py")
    .add_local_file("auth.py", remote_path=f"{APP_DIR}/auth.py")
    .add_local_file("azure_voice.py", remote_path=f"{APP_DIR}/azure_voice.py")
    .add_local_file("kokoro_voice.py", remote_path=f"{APP_DIR}/kokoro_voice.py")
    .add_local_file("tinyvoca_voice.py", remote_path=f"{APP_DIR}/tinyvoca_voice.py")
    .add_local_file("synth_pipeline.py", remote_path=f"{APP_DIR}/synth_pipeline.py")
    .add_local_file("voice_clone.py", remote_path=f"{APP_DIR}/voice_clone.py")
    .add_local_file("study_buddy.py", remote_path=f"{APP_DIR}/study_buddy.py")
    .add_local_file("voice_clone_worker.py", remote_path=f"{APP_DIR}/voice_clone_worker.py")
    .add_local_file("durability.py", remote_path=f"{APP_DIR}/durability.py")
    .add_local_file("features.py", remote_path=f"{APP_DIR}/features.py")
    .add_local_file("errors.py", remote_path=f"{APP_DIR}/errors.py")
    .add_local_file("migrations.py", remote_path=f"{APP_DIR}/migrations.py")
    .add_local_file("identity.py", remote_path=f"{APP_DIR}/identity.py")
    .add_local_file("anchors.py", remote_path=f"{APP_DIR}/anchors.py")
    .add_local_file("sync.py", remote_path=f"{APP_DIR}/sync.py")
    .add_local_file("agent_tools.py", remote_path=f"{APP_DIR}/agent_tools.py")
    .add_local_file("agent_web.py", remote_path=f"{APP_DIR}/agent_web.py")
    .add_local_file("together.py", remote_path=f"{APP_DIR}/together.py")
    .add_local_file("together.html", remote_path=f"{APP_DIR}/together.html")
    .add_local_file("consent_pages.py", remote_path=f"{APP_DIR}/consent_pages.py")
    .add_local_file("index.html", remote_path=f"{APP_DIR}/index.html")
    .add_local_file("voice_studio.html", remote_path=f"{APP_DIR}/voice_studio.html")
    .add_local_file("desktop.html", remote_path=f"{APP_DIR}/desktop.html")
)

gpu_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "sox", "libsox-dev")
    .pip_install(
        "torch",
        "torchaudio",
        "qwen-tts",
        "soundfile",
        "numpy",
        "huggingface_hub",
    )
    .run_commands(
        f'python -c "from huggingface_hub import snapshot_download; '
        f'snapshot_download(\'{QWEN_MODEL_ID}\')"'
    )
)


@app.cls(
    image=gpu_image,
    gpu=["L4", "A10G", "L40S", "T4"],
    scaledown_window=300,
    timeout=300,
)
class Qwen3TTSWorker:
    @modal.enter()
    def load_model(self):
        import torch
        from qwen_tts import Qwen3TTSModel

        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        self.model = Qwen3TTSModel.from_pretrained(
            QWEN_MODEL_ID,
            device_map="cuda:0",
            dtype=dtype,
        )

    @modal.method()
    def ping(self) -> bool:
        return True

    @modal.method()
    def synthesize(
        self,
        text: str,
        ref_wav_bytes: bytes,
        ref_text: str,
        settings: dict | None = None,
    ) -> dict:
        import subprocess
        import tempfile
        import wave
        import numpy as np
        import soundfile as sf
        import torch

        cfg = settings or {}
        seed = int(cfg.get("seed", 38))
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)

        # Detect language cleanly ("English" or "Auto")
        lang_code = str(cfg.get("lang_code", "auto")).lower()
        language = "English" if lang_code == "en" else "Auto"

        with tempfile.TemporaryDirectory() as td:
            ref_path = os.path.join(td, "ref.wav")
            raw_path = os.path.join(td, "raw.wav")
            out_path = os.path.join(td, "out.wav")
            with open(ref_path, "wb") as f:
                f.write(ref_wav_bytes)

            wavs, sr = self.model.generate_voice_clone(
                text=text,
                language=language,
                ref_audio=ref_path,
                ref_text=ref_text,
                temperature=float(cfg.get("temperature", 0.68)),
                top_p=float(cfg.get("top_p", 0.93)),
                top_k=int(cfg.get("top_k", 40)),
                repetition_penalty=float(cfg.get("repetition_penalty", 1.05)),
                max_new_tokens=int(cfg.get("max_tokens", 280)),
            )
            audio = np.asarray(wavs[0], dtype=np.float32)
            sf.write(raw_path, audio, int(sr), subtype="PCM_16")

            # Apply FFmpeg DSP (speed, pitch shift, warmth, presence, gain)
            speed = max(0.65, min(1.5, float(cfg.get("speed", 1.0))))
            pitch_st = max(-6.0, min(6.0, float(cfg.get("pitch_semitones", 0.0))))
            warmth = max(-8.0, min(8.0, float(cfg.get("warmth_db", 0.0))))
            presence = max(-8.0, min(8.0, float(cfg.get("presence_db", 0.0))))
            gain = max(-10.0, min(10.0, float(cfg.get("gain_db", 0.0))))

            filters = []
            if abs(pitch_st) > 0.05:
                pitch_ratio = 2.0 ** (pitch_st / 12.0)
                filters.append(f"asetrate={int(sr)}*{pitch_ratio:.6f}")
                filters.append(f"aresample={int(sr)}")
                speed = max(0.5, min(2.0, speed / pitch_ratio))
            if abs(speed - 1.0) > 0.01:
                filters.append(f"atempo={speed:.4f}")
            if abs(warmth) > 0.1:
                filters.append(f"bass=g={warmth:.1f}:f=180")
            if abs(presence) > 0.1:
                filters.append(f"treble=g={presence:.1f}:f=3200")
            if abs(gain) > 0.1:
                filters.append(f"volume={gain:.1f}dB")

            if filters:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-i", raw_path,
                        "-af", ",".join(filters),
                        "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le",
                        out_path,
                    ],
                    check=True,
                )
            else:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-i", raw_path,
                        "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le",
                        out_path,
                    ],
                    check=True,
                )

            with wave.open(out_path, "rb") as w:
                nframes = w.getnframes()
                out_sr = w.getframerate()
                pcm = np.frombuffer(w.readframes(nframes), dtype="<i2").astype(np.float32) / 32768.0
                dur = round(nframes / float(out_sr), 2) if out_sr else 0.0
                buckets = 48
                if len(pcm) >= buckets:
                    chunks = np.array_split(np.abs(pcm), buckets)
                    peaks = [round(float(np.max(c)), 3) for c in chunks]
                else:
                    peaks = [0.2] * buckets

            with open(out_path, "rb") as f:
                wav_bytes = f.read()

            return {
                "ok": True,
                "wav_bytes": wav_bytes,
                "duration_sec": dur,
                "peaks": peaks,
            }


@app.function(
    image=web_image,
    cpu=2.0,
    memory=2048,
    # The PDF page cache lives in process memory, so a second container would
    # 404 page images for PDFs uploaded to the first one.
    max_containers=1,
    scaledown_window=300,
    volumes={DATA_DIR: data_vol},
    secrets=[modal.Secret.from_name("mnfz-secrets")],
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label="mnfz")
def web():
    import sys

    os.chdir(APP_DIR)
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)

    for folder in ("audio_cache", "voice_clones", "user_pdfs"):
        vol_path = os.path.join(DATA_DIR, folder)
        app_path = os.path.join(APP_DIR, folder)
        os.makedirs(vol_path, exist_ok=True)
        if not os.path.exists(app_path):
            os.symlink(vol_path, app_path)

    os.environ["MNFZ_BUILD_ID"] = BUILD_ID
    os.environ.setdefault("MNFZ_DATA_DIR", DATA_DIR)
    # Public download links for the unsigned desktop previews.
    os.environ.setdefault("MNFZ_MAC_DOWNLOAD_URL", f"{RELEASE}/Mnfz-Apple-Silicon.zip")
    os.environ.setdefault("MNFZ_WINDOWS_DOWNLOAD_URL", f"{RELEASE}/Mnfz-Windows-x64.exe")
    os.environ.setdefault("MNFZ_PREVIEW_MAC", "1")
    os.environ.setdefault("MNFZ_PREVIEW_WINDOWS", "1")
    os.environ["MNFZ_MODAL_GPU_VOICE"] = "1"
    os.environ.setdefault("SYNTH_TIMEOUT_SECONDS", "120")
    os.environ.setdefault("MNFZ_DB_PATH", os.path.join(DATA_DIR, "mnfz_users.db"))

    from app import app as fastapi_app

    # Writes are acknowledged only after the volume holds them (see durability.py).
    import durability

    durability.install(data_vol.commit, os.environ["MNFZ_DB_PATH"])

    return fastapi_app
