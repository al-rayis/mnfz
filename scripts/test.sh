#!/usr/bin/env bash
# Run the Python test suite against disposable storage. Never touches ./mnfz_users.db,
# the live audio cache, saved PDFs or any credential from .env.
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d "${TMPDIR:-/tmp}/mnfz-test.XXXXXX")"
trap 'rm -rf "$T"' EXIT
mkdir -p "$T"/{data,audio,pdfrender,clones}
PY="${MNFZ_PYTHON:-.venv311/bin/python}"
env MNFZ_DB_PATH="$T/data/test.db" MNFZ_DATA_DIR="$T/data" AUDIO_CACHE_DIR="$T/audio" \
    PDF_RENDER_CACHE_DIR="$T/pdfrender" MNFZ_VOICE_CLONES_DIR="$T/clones" \
    AZURE_TTS_ENABLED=0 AZURE_SPEECH_KEY= AZURE_SPEECH_REGION= JWT_SECRET=test-only-secret \
    GOOGLE_CLIENT_ID= ADMIN_KEY= PREWARM_PARAGRAPHS=0 \
    "$PY" -m unittest discover -s tests -t . "$@"
