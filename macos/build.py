"""Build a self-contained Apple Silicon app. Run from the Mnfz checkout."""
import hashlib
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

MAC = Path(__file__).resolve().parent
ROOT = MAC.parent
OUT = ROOT / "output/mac"
APP = OUT / "Mnfz.app"
CONTENTS = APP / "Contents"
RES = CONTENTS / "Resources"
BIN = RES / "runtime/bin"
LIB = RES / "runtime/lib"
SITE = LIB / "python3.12/site-packages"
QWEN = Path(os.environ.get("QWEN_TTS_MODEL_DIR", "~/.local/share/rayis-voice/qwen")).expanduser()
ARCHIVE = OUT / "Mnfz-Apple-Silicon.zip"
IDENTITY = os.environ.get("MNFZ_SIGN_IDENTITY", "-")
PROFILE = os.environ.get("MNFZ_NOTARY_PROFILE")
PDF_SHA = "1011b38553532d7078c59f26b15a471f8dae00f101b60e2add9b8511737a1ce0"


def run(*args):
    subprocess.run(args, check=True, cwd=ROOT)


def copy_files(source, dest, names):
    for name in names:
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, target)


def stage():
    if APP.exists():
        shutil.rmtree(APP)
    BIN.mkdir(parents=True)
    LIB.mkdir(exist_ok=True)
    # uv's portable interpreter has relative library paths. Homebrew and
    # system interpreters would leave the app dependent on the build Mac.
    run("uv", "python", "install", "3.12.13")
    py = Path(subprocess.check_output(
        ["uv", "python", "find", "--managed-python", "3.12.13"], text=True).strip()).resolve()
    copy_files(py.parent, BIN, ["python3.12"])
    copy_files(py.parent.parent / "lib", LIB, ["libpython3.12.dylib"])
    shutil.copytree(py.parent.parent / "lib/python3.12", LIB / "python3.12",
                    ignore=shutil.ignore_patterns("site-packages", "__pycache__", "*.pyc"))
    os.environ["MACOSX_DEPLOYMENT_TARGET"] = "15.0"
    run("uv", "pip", "install", "--quiet", "--only-binary", ":all:", "--link-mode", "copy",
        "--python", py, "--python-platform", "aarch64-apple-darwin", "--target", SITE,
        "-r", MAC / "requirements.txt")
    shutil.rmtree(SITE / "bin", ignore_errors=True)
    next((SITE / "imageio_ffmpeg/binaries").glob("ffmpeg-macos-*")).rename(BIN / "ffmpeg")
    (BIN / "piper").write_text('#!/bin/sh\nexec "${0%/*}/python3.12" -I -B -u -m piper "$@"\n')
    (BIN / "piper").chmod(0o755)
    # Allowlist all weights. Never stage the enclosing directory (private
    # recordings, profiles, dev credentials, caches and account data).
    for line in (MAC / "models.sha256").read_text().splitlines():
        expected, path = line.split()
        folder, name = path.split("/", 1)
        source = {"models": ROOT / "models", "qwen": QWEN}[folder]
        copy_files(source, RES / folder, [name])
        with (RES / path).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise RuntimeError(f"Incorrect model or configuration: {path}")


def web_assets(res, out):
    pdf = out / "pdf.tgz"
    if not pdf.exists():
        run("curl", "-fsSL", "--retry", "3", "-o", pdf,
            "https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-4.10.38.tgz")
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_SHA:
        pdf.unlink()
        raise RuntimeError("PDF.js checksum mismatch")
    with tarfile.open(pdf) as archive:
        for item in archive:
            if item.isfile() and (item.name in ("package/LICENSE", "package/legacy/build/pdf.min.mjs",
                    "package/legacy/build/pdf.worker.min.mjs")
                    or item.name.startswith(("package/cmaps/", "package/standard_fonts/"))):
                rel = item.name.removeprefix("package/").removeprefix("legacy/build/")
                target = res / "pdfjs" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(item).read())


    copy_files(ROOT, res, ["LICENSE", "app.py", "auth.py", "azure_voice.py", "kokoro_voice.py",
                           "tinyvoca_voice.py", "voice_clone.py", "voice_clone_worker.py",
                           "study_buddy.py", "synth_pipeline.py", "index.html", "voice_studio.html",
                           "durability.py", "features.py", "errors.py", "migrations.py", "identity.py", "anchors.py", "sync.py", "agent_tools.py", "agent_web.py", "consent_pages.py", "together.py", "together.html"])
    copy_files(ROOT / "static" / "ui", res / "static" / "ui", [p.name for p in (ROOT / "static/ui").glob("*.*")])
    copy_files(ROOT / "desktop_runtime", res, ["server.py", "THIRD_PARTY.md"])
    copy_files(ROOT / "static", res / "static", [p.name for p in (ROOT / "static").glob("mnfz-logo*.png")])
    copy_files(ROOT, res, subprocess.check_output(["git", "ls-files", "third_party"],
                                                  text=True, cwd=ROOT).splitlines())
    for page in ("index.html", "voice_studio.html"):
        path = res / page
        html = re.sub(r"(?m)^.*@font-face.*framerusercontent.*$", "", path.read_text(encoding="utf-8"))
        html = re.sub(r"(?m)^.*cdnjs.cloudflare.com/ajax/libs/pdf.js/.*$", "", html)
        path.write_text(html, encoding="utf-8")


def frontend():
    web_assets(RES, OUT)
    (CONTENTS / "MacOS").mkdir(exist_ok=True)
    with (CONTENTS / "Info.plist").open("wb") as f:
        plistlib.dump(dict(CFBundleName="Mnfz", CFBundleExecutable="Mnfz", CFBundleIconFile="Mnfz",
                           CFBundleIdentifier="tech.mnfz.reader", CFBundlePackageType="APPL",
                           CFBundleShortVersionString="1.0.0", CFBundleVersion="1",
                           LSMinimumSystemVersion="15.0", NSHighResolutionCapable=True,
                           NSMicrophoneUsageDescription="Record a voice sample to create a voice on this Mac."), f)
    run("swiftc", "-target", "arm64-apple-macosx14.0", MAC / "icon.swift", "-o", OUT / "icon")
    run(OUT / "icon", OUT)
    run("iconutil", "-c", "icns", OUT / "Mnfz.iconset", "-o", RES / "Mnfz.icns")
    run("swiftc", "-O", "-target", "arm64-apple-macosx14.0", MAC / "Mnfz.swift",
        "-o", CONTENTS / "MacOS/Mnfz")


def sign():
    def codesign(path):
        flags = ["--options", "runtime", "--timestamp"] if IDENTITY != "-" else []
        if path == APP and IDENTITY != "-":
            permissions = OUT / "entitlements.plist"
            permissions.write_bytes(plistlib.dumps({"com.apple.security.device.audio-input": True}))
            flags.extend(["--entitlements", permissions])
        run("codesign", "--force", "--sign", IDENTITY, *flags, path)

    if IDENTITY != "-":
        for path in RES.rglob("*"):
            if path.is_file() and (path.suffix in (".so", ".dylib")
                                   or path.name in ("python3.12", "ffmpeg")):
                codesign(path)
    codesign(APP)
    run("codesign", "--verify", "--strict", APP)


def archive():
    run("codesign", "--verify", "--strict", APP)
    tmp = OUT / "staging.zip"
    tmp.unlink(missing_ok=True)
    def compress():
        run("ditto", "-c", "-k", "--norsrc", "--keepParent", APP, tmp)
    compress()
    if PROFILE:
        run("xcrun", "notarytool", "submit", tmp, "--keychain-profile", PROFILE, "--wait")
        run("xcrun", "stapler", "staple", APP)
        tmp.unlink()
        compress()
    tmp.replace(ARCHIVE)
    with ARCHIVE.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    ARCHIVE.with_suffix(".zip.sha256").write_text(f"{digest}  {ARCHIVE.name}\n")
    print(ARCHIVE)


if __name__ == "__main__":
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        sys.exit("Build Mnfz on an Apple Silicon Mac.")
    if PROFILE and IDENTITY == "-":
        sys.exit("Set MNFZ_SIGN_IDENTITY for notarization.")
    action = sys.argv[1:] or ["stage", "app", "archive"]
    for step in action:
        if step == "stage":
            stage()
        elif step == "app":
            frontend()
            sign()
        elif step == "archive":
            archive()
        else:
            sys.exit("Expected stage, app or archive")
