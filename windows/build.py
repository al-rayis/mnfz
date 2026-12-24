"""Build a Windows 11 x64 offline installer on a standard Windows runner."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import os
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
WIN = ROOT / "windows"
OUT = ROOT / "output/win"
APP = OUT / "app"
PY = APP / "runtime"
SITE = PY / "Lib/site-packages"
sys.path.insert(0, str(ROOT))
from macos.build import web_assets

QWEN = "https://huggingface.co/iNdioNicarao/Qwen3-TTS-12Hz-0.6B-Base-ONNX/resolve/37f43776bd9e2f1ddd48e3cfda77ff017db9b054/"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/7e394cbe8861b97c4b4bccbae60f2ce57dcd916f/"
TINY = "https://huggingface.co/oddadmix/tiny-voca-arabic-v2.1/resolve/76286d814a7384ecd7fc0dc527034d8e6a2e2494/onnx/"


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def verify(target, expected):
    with target.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise RuntimeError(f"Bad checksum: {target}")


def fetch(url, target, expected):
    target.parent.mkdir(parents=True, exist_ok=True)
    run("curl.exe", "-fsSL", "--retry", "4", "--retry-all-errors", "--max-time", "420",
        "--output", target, url)
    verify(target, expected)
    return target


def weights():
    catt = fetch("https://github.com/abjadai/catt/releases/download/v2/ed_model_onnx.zip",
                 OUT / "catt.zip", "75d2a6360725c7e0bbb238b5a950f621fb8e30b21ad7c65e91e0f36759bcb3ce")
    with zipfile.ZipFile(catt) as archive:
        archive.extractall(APP / "models/catt-ed")
    jobs = []
    for line in (ROOT / "macos/models.sha256").read_text().splitlines():
        digest, name = line.split()
        path = Path(name)
        if path.parts[0] != "models":
            continue
        if path.parent.name == "catt-ed":
            verify(APP / name, digest)
            continue
        if path.parent.name.startswith("tiny-voca"):
            base = TINY
        else:
            base = PIPER + ("en/en_US/lessac/medium/" if path.name.startswith("en_") else "ar/ar_JO/kareem/medium/")
        jobs.append((base + path.name, APP / name, digest))
    for line in (WIN / "qwen.sha256").read_text().splitlines():
        digest, name = line.split()
        dest = APP if name.endswith(".py") else APP / "qwen"
        jobs.append((QWEN + name, dest / name, digest))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(lambda args: fetch(*args), jobs):
            print("Validated", result.name, flush=True)


def runtime():
    package = fetch("https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
                    OUT / "py.zip", "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3")
    with zipfile.ZipFile(package) as archive:
        archive.extractall(PY)
    (PY / "python312._pth").write_text("python312.zip\n.\nLib/site-packages\n..\nimport site\n")
    run(sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--no-compile",
        "--only-binary=:all:", "--target", SITE, "-r", WIN / "requirements.txt")
    shutil.rmtree(SITE / "bin", ignore_errors=True)
    next((SITE / "imageio_ffmpeg/binaries").glob("ffmpeg*.exe")).rename(PY / "ffmpeg.exe")
    # Include the app-local Visual C++ runtime used by native Python wheels.
    vs = Path(os.environ["ProgramFiles"]) / "Microsoft Visual Studio/2022"
    crt = sorted(vs.glob("*/VC/Redist/MSVC/*/x64/Microsoft.VC*.CRT"))
    if not crt:
        raise RuntimeError("Visual Studio 2022 x64 CRT not found")
    for dll in crt[-1].glob("*.dll"):
        shutil.copy2(dll, PY / dll.name)


def launcher():
    sdk = fetch("https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3537.50/microsoft.web.webview2.1.0.3537.50.nupkg",
                OUT / "webview.zip", "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa")
    refs = []
    with zipfile.ZipFile(sdk) as archive:
        for name in archive.namelist():
            if name.startswith("lib/net462/") and name.endswith(("Core.dll", "WinForms.dll")):
                refs.append("/reference:" + str(APP / Path(name).name))
            elif name != "runtimes/win-x64/native/WebView2Loader.dll" and not name.lower().endswith("license.txt"):
                continue
            (APP / Path(name).name).write_bytes(archive.read(name))
    icon = (WIN / "icon.png").read_bytes()
    (OUT / "Mnfz.ico").write_bytes(struct.pack("<HHHBBBBHHII",0,1,1,0,0,0,0,1,32,len(icon),22) + icon)
    run(Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe",
        "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/out:" + str(APP / "Mnfz.exe"),
        "/reference:System.Drawing.dll", "/reference:System.Windows.Forms.dll",
        "/win32icon:" + str(OUT / "Mnfz.ico"), *refs, WIN / "Mnfz.cs")


if __name__ == "__main__":
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12):
        sys.exit("Build with 64-bit Python 3.12 on Windows.")
    if APP.exists():
        shutil.rmtree(APP)
    APP.mkdir(parents=True)
    launcher()
    runtime()
    weights()
    web_assets(APP, OUT)
    run("iscc.exe", "/Qp", WIN / "setup.iss")
    installer = OUT / "Mnfz-Windows-x64.exe"
    print("Installer bytes:", installer.stat().st_size)
    if installer.stat().st_size >= 2**31:
        raise RuntimeError("Installer exceeds release asset limit")
    with installer.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    installer.with_suffix(".exe.sha256").write_text(f"{digest}  {installer.name}\n")
