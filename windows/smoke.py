"""Run using the installed interpreter, with network-based model loading disabled."""
import json
import mimetypes
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import wave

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

def clone_check(folder):
    """Enrol a machine-generated reference, then speak English and Arabic with it."""
    reference = ("The library opens early in the morning, and readers quietly "
                 "choose a book before the day begins.")
    source = Path(folder) / "reference.wav"
    app.piper_synth(reference, "en_US-lessac-medium", str(source))
    profile = voice_clone.enroll_voice(source.read_bytes(), source.name, "Package check", reference)
    try:
        for language, text in (("English", "Your book is ready to read."),
                               ("Arabic", "مرحبا بكم في منفذ.")):
            output = Path(folder) / (language + ".wav")
            started = time.time()
            voice_clone.synthesize(text, profile["id"], str(output))
            with wave.open(str(output)) as audio:
                seconds = audio.getnframes() / audio.getframerate()
                samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
            assert 0.5 < seconds < 20 and np.abs(samples).max() > 1000, (language, seconds)
            print(f"Cloned {language}: {seconds:.1f}s of audio in {time.time() - started:.0f}s")
    finally:
        voice_clone.delete_profile(profile["id"])


try:
    with tempfile.TemporaryDirectory() as folder:
        clone_check(folder)
finally:
    voice_clone.close()
