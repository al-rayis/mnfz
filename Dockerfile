FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg wget \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

# Download Piper TTS models
RUN mkdir -p models && \
    wget -q -O models/en_US-lessac-medium.onnx \
      https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx && \
    wget -q -O models/en_US-lessac-medium.onnx.json \
      https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json && \
    wget -q -O models/ar_JO-kareem-medium.onnx \
      https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx && \
    wget -q -O models/ar_JO-kareem-medium.onnx.json \
      https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx.json

# tiny-voca Arabic voices v2.1 (pinned revision) + CATT diacritizer, checked against known hashes.
RUN mkdir -p models/tiny-voca-arabic-v2.1 models/catt-ed && \
    wget -q -O models/tiny-voca-arabic-v2.1/model.onnx \
      https://huggingface.co/oddadmix/tiny-voca-arabic-v2.1/resolve/76286d814a7384ecd7fc0dc527034d8e6a2e2494/onnx/model.onnx && \
    wget -q -O models/tiny-voca-arabic-v2.1/model.json \
      https://huggingface.co/oddadmix/tiny-voca-arabic-v2.1/resolve/76286d814a7384ecd7fc0dc527034d8e6a2e2494/onnx/model.json && \
    wget -q -O /tmp/catt-ed.zip \
      https://github.com/abjadai/catt/releases/download/v2/ed_model_onnx.zip && \
    printf '%s\n' \
      "5e4d26c9188345142080dd84f1382678e8ec066798bdf36607a42ad23ab2d1ca  models/tiny-voca-arabic-v2.1/model.onnx" \
      "e622c35c3a872633b6655da174fd20fc26572816f321678c3c379d9f8031a984  models/tiny-voca-arabic-v2.1/model.json" \
      "75d2a6360725c7e0bbb238b5a950f621fb8e30b21ad7c65e91e0f36759bcb3ce  /tmp/catt-ed.zip" \
      | sha256sum -c - && \
    python -m zipfile -e /tmp/catt-ed.zip models/catt-ed && rm /tmp/catt-ed.zip

COPY third_party ./third_party
COPY static ./static
COPY chrome-extension ./chrome-extension
COPY hermes-skill ./hermes-skill
COPY app.py azure_voice.py kokoro_voice.py tinyvoca_voice.py synth_pipeline.py voice_clone.py voice_clone_worker.py study_buddy.py durability.py features.py errors.py migrations.py identity.py anchors.py sync.py agent_tools.py agent_web.py together.py together.html consent_pages.py index.html voice_studio.html desktop.html auth.py ./

EXPOSE 8001

# --proxy-headers: behind Cloudflare's Worker (or any ingress) the request arrives as plain
# HTTP; trust X-Forwarded-Proto so cookies are still marked Secure on https.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8001", "--proxy-headers", "--forwarded-allow-ips", "*"]
