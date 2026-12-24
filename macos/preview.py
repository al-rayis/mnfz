"""Preview the download page on loopback without exposing the development API."""
import os
from pathlib import Path
import sys

import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

root = Path(__file__).resolve().parent.parent
os.chdir(root)
sys.path.insert(0, str(root))
os.environ.update(MNFZ_PREVIEW_MAC="1", MNFZ_MAC_DOWNLOAD_URL="", MNFZ_PREVIEW_WINDOWS="1", MNFZ_WINDOWS_DOWNLOAD_URL="")

from app import desktop_page, download_desktop, download_windows, serve_static_asset

preview = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
preview.get("/desktop")(desktop_page)
preview.get("/desktop/download")(download_desktop)
preview.get("/desktop/download/windows")(download_windows)
preview.get("/assets/{filename}")(serve_static_asset)


@preview.get("/")
def online():
    return RedirectResponse("https://mnfz.tech/")


if __name__ == "__main__":
    uvicorn.run(preview, host="127.0.0.1", port=49377)
