"""Test-only launcher (never shipped): disposable storage, synthetic sign-in, fixed port.

    .venv311/bin/python tests/browser/testserver.py
"""
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
PORT = int(os.environ.get("MNFZ_TEST_PORT", "8765"))
TMP = tempfile.mkdtemp(prefix="mnfz-browser-")
os.environ.update(
    MNFZ_DB_PATH=f"{TMP}/test.db", MNFZ_DATA_DIR=TMP, AUDIO_CACHE_DIR=f"{TMP}/audio",
    PDF_RENDER_CACHE_DIR=f"{TMP}/pdfrender", MNFZ_VOICE_CLONES_DIR=f"{TMP}/clones", AZURE_TTS_ENABLED="0",
    AZURE_SPEECH_KEY="", AZURE_SPEECH_REGION="", JWT_SECRET="test-only-secret", GOOGLE_CLIENT_ID="test-client",
    PREWARM_PARAGRAPHS="0", MNFZ_PUBLIC_URL=f"http://127.0.0.1:{PORT}")
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402
from fastapi import Response  # noqa: E402

import app as server  # noqa: E402
import auth  # noqa: E402
import identity  # noqa: E402


# Many browser tests pair from one address; the real limits are covered by the unit tests.
_limit = identity.rate_limit
identity.rate_limit = lambda bucket, limit, window: _limit(bucket, limit * 100, window)


# Stands in for Google's signature check only: the token carries the nonce and subject the test chose.
def _fake_google(token: str):
    kind, _, rest = token.partition(".")
    nonce, _, sub = rest.partition(".")
    return {"sub": sub, "email": f"{sub}@example.test", "name": "Signed In", "nonce": nonce} if kind == "test" else None


auth.verify_google_token = _fake_google


@server.app.get("/__test__/login")
def test_login(response: Response, user: str = "a"):
    found = auth.get_or_create_user({"sub": f"test-{user}", "email": f"{user}@example.test", "name": user.upper()})
    raw, _ = identity.create_session(found["id"])
    response.set_cookie(identity.SESSION_COOKIE, raw, httponly=True, samesite="lax", path="/")
    return {"id": found["id"]}


if __name__ == "__main__":
    uvicorn.run(server.app, host="127.0.0.1", port=PORT, log_level="warning")
