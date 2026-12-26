"""Private backend for the Windows WebView2 and macOS WebKit windows."""
import mimetypes
import os
from pathlib import Path
import secrets
import sys
import threading

ROOT = Path(__file__).resolve().parent
# The port is part of the desktop IndexedDB origin. Never silently switch it.
HOST = "127.0.0.1"
PORT = 49376
AUTHORITY = f"{HOST}:{PORT}"


def configure():
    os.umask(0o077)
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    windows = sys.platform == "win32"
    data = (Path(os.environ["LOCALAPPDATA"]) / "Mnfz" if windows
            else Path.home() / "Library/Application Support/Mnfz")
    data.mkdir(parents=True, exist_ok=True)
    bin_dir = ROOT / ("runtime" if windows else "runtime/bin")
    paths = [bin_dir, Path(os.environ["SystemRoot"]) / "System32"] if windows else [bin_dir, "/usr/bin", "/bin"]
    os.environ.update(
        MNFZ_DESKTOP="1",
        MNFZ_MODAL_GPU_VOICE="0",
        MNFZ_DATA_DIR=str(data),
        # Notes and Mnjm live beside the user's other data, never inside the installed app.
        MNFZ_DB_PATH=str(data / "mnfz.db"),
        MNFZ_VOICE_CLONES_DIR=str(data / "Voices"),
        AUDIO_CACHE_DIR=str(data / "Audio"),
        QWEN_TTS_MODEL_DIR=str(ROOT / "qwen"),
        RAYIS_VOICE_PYTHON=sys.executable,
        PIPER_EXEC=sys.executable if windows else str(bin_dir / "piper"),
        PATH=os.pathsep.join(map(str, paths)),
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HOME=str(data / "Models"),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        SYNTH_TIMEOUT_SECONDS="600" if windows else "180",
    )
    for key in ("GOOGLE_CLIENT_ID", "AZURE_SPEECH_KEY", "ADMIN_KEY", "JWT_SECRET"):
        os.environ.pop(key, None)


def create_app(token):
    # The Windows registry can give .mjs a non-script type, which blocks PDF.js.
    mimetypes.add_type("text/javascript", ".mjs")
    from fastapi import Request, Response
    from fastapi.staticfiles import StaticFiles
    from app import app

    app.mount("/pdfjs", StaticFiles(directory=ROOT / "pdfjs"))

    @app.middleware("http")
    async def private_session(request: Request, call_next):
        # Protect all endpoints, including downloads and recordings, from browsers
        # and other programs sharing the loopback interface.
        if (request.headers.get("host") != AUTHORITY
                or request.headers.get("origin", "http://" + AUTHORITY) != "http://" + AUTHORITY
                or not secrets.compare_digest(request.cookies.get("mnfz_window", "").encode(), token)):
            return Response(status_code=403)
        if request.url.path.startswith(("/auth/", "/user/", "/admin/", "/waitlist",
                                        "/desktop", "/voice-clone/import-rayis",
                                        "/docs", "/redoc", "/openapi.json")):
            return Response(status_code=404)
        response = await call_next(request)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; font-src 'self' data: blob:; media-src 'self' blob: data:; "
                "worker-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'self'"
            )
        return response

    return app


def main():
    # Reserve stdout for the one-line launcher handshake. Model libraries
    # may log while the background warm-up thread is starting.
    control = sys.stdout
    sys.stdout = sys.stderr
    configure()
    import uvicorn

    token = sys.stdin.buffer.readline().strip()
    if len(token) < 32:
        raise SystemExit("Open Mnfz to start the reader.")

    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                print(f"READY {PORT}", file=control, flush=True)

    server = Server(uvicorn.Config(create_app(token), host=HOST, port=PORT,
                                  proxy_headers=False, access_log=False,
                                  log_level="warning", timeout_graceful_shutdown=3))

    def watch_window():
        sys.stdin.buffer.read()
        server.should_exit = True

    threading.Thread(target=watch_window, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
