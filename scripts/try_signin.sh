#!/bin/bash
# Real Google sign-in on this Mac, against throwaway storage. Open http://localhost:8001 and sign in.
# Only GOOGLE_CLIENT_ID is read from .env; nothing is printed or written there.
cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d)
: "${GOOGLE_CLIENT_ID:=$(sed -n 's/^GOOGLE_CLIENT_ID=//p' .env | tr -d '"'"'"'\r')}"
[ -n "$GOOGLE_CLIENT_ID" ] || { echo "GOOGLE_CLIENT_ID is not set in .env"; exit 1; }
export GOOGLE_CLIENT_ID MNFZ_DB_PATH="$T/try.db" MNFZ_DATA_DIR="$T" AUDIO_CACHE_DIR="$T/audio" \
       PDF_RENDER_CACHE_DIR="$T/render" MNFZ_VOICE_CLONES_DIR="$T/clones" AZURE_TTS_ENABLED=0 PREWARM_PARAGRAPHS=0 \
       JWT_SECRET="$(openssl rand -hex 32)" MNFZ_PUBLIC_URL="http://localhost:${PORT:-8001}"
echo "Open http://localhost:${PORT:-8001}  (Ctrl+C to stop; data is discarded)"
exec .venv311/bin/python -m uvicorn app:app --host 127.0.0.1 --port "${PORT:-8001}" --log-level warning
