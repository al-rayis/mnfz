"""Modal deployment entrypoint for Mnfz (https://mnfz.tech).

Deploy with:
    modal deploy modal_app.py

Runs the full FastAPI application (PDF reader, Piper EN/AR TTS, TinyVoca Arabic
MSA, synchronized word highlighting, red pen sticky notes, and Voice Studio UI)
on Modal serverless compute with persistent Volume storage at /data.
"""

import os
import modal

APP_DIR = "/app"
DATA_DIR = "/data"

app = modal.App("mnfz")

data_vol = modal.Volume.from_name("mnfz-data", create_if_missing=True)

image = (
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
    .add_local_file("app.py", remote_path=f"{APP_DIR}/app.py")
    .add_local_file("auth.py", remote_path=f"{APP_DIR}/auth.py")
    .add_local_file("azure_voice.py", remote_path=f"{APP_DIR}/azure_voice.py")
    .add_local_file("kokoro_voice.py", remote_path=f"{APP_DIR}/kokoro_voice.py")
    .add_local_file("tinyvoca_voice.py", remote_path=f"{APP_DIR}/tinyvoca_voice.py")
    .add_local_file("synth_pipeline.py", remote_path=f"{APP_DIR}/synth_pipeline.py")
    .add_local_file("voice_clone.py", remote_path=f"{APP_DIR}/voice_clone.py")
    .add_local_file("voice_clone_worker.py", remote_path=f"{APP_DIR}/voice_clone_worker.py")
    .add_local_file("index.html", remote_path=f"{APP_DIR}/index.html")
    .add_local_file("voice_studio.html", remote_path=f"{APP_DIR}/voice_studio.html")
    .add_local_file("desktop.html", remote_path=f"{APP_DIR}/desktop.html")
)


@app.function(
    image=image,
    cpu=2.0,
    memory=2048,
    scaledown_window=300,
    volumes={DATA_DIR: data_vol},
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label="mnfz")
def web():
    import sys

    os.chdir(APP_DIR)
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)

    # Persist audio cache & voice clone profiles on the Modal Volume
    for folder in ("audio_cache", "voice_clones"):
        vol_path = os.path.join(DATA_DIR, folder)
        app_path = os.path.join(APP_DIR, folder)
        os.makedirs(vol_path, exist_ok=True)
        if not os.path.exists(app_path):
            os.symlink(vol_path, app_path)

    os.environ.setdefault("MNFZ_DB_PATH", os.path.join(DATA_DIR, "mnfz_users.db"))

    from app import app as fastapi_app

    return fastapi_app
