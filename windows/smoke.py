"""Run using the installed interpreter, with network-based model loading disabled."""
import json
import mimetypes
from pathlib import Path
import subprocess
import sys

print("System type for .mjs:", mimetypes.guess_type("pdf.min.mjs")[0])
import server
server.configure()
import fitz
import numpy as np
from piper import PiperVoice
import tinyvoca_voice
import voice_clone
import app

assert voice_clone.availability()["available"]
assert len(tinyvoca_voice.list_voices()) == 8
tinyvoca_voice._get_model()
for p in Path("models").glob("*.onnx"):
    assert PiperVoice.load(p).config.sample_rate > 0
subprocess.run(["ffmpeg", "-version"], check=True, stdout=subprocess.DEVNULL)
doc = fitz.open()
doc.new_page().insert_text((40, 50), "Offline reader")
assert app._parse_pdf(doc.tobytes())[0] == 1
doc.close()
print("PDF extraction, FFmpeg, Piper and TinyVoca ready")
try:
    proc = voice_clone._ensure_worker_locked()
    proc.stdin.write('{"cmd":"ping"}\n')
    proc.stdin.flush()
    assert json.loads(proc.stdout.readline())["pong"]
    print("ONNX voice worker ready")
finally:
    voice_clone.close()
