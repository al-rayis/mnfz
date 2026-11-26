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

# tiny-voca Arabic voice (pinned revision) + CATT diacritizer, checked against known hashes.
RUN mkdir -p models/tiny-voca-arabic models/catt-ed && \
    wget -q -O models/tiny-voca-arabic/model.onnx \
      https://huggingface.co/oddadmix/tiny-voca-arabic/resolve/30da3c16a88655862a5eb815e9995e71d7eb227c/onnx/model.onnx && \
    wget -q -O models/tiny-voca-arabic/model.json \
      https://huggingface.co/oddadmix/tiny-voca-arabic/resolve/30da3c16a88655862a5eb815e9995e71d7eb227c/onnx/model.json && \
    wget -q -O /tmp/catt-ed.zip \
      https://github.com/abjadai/catt/releases/download/v2/ed_model_onnx.zip && \
    printf '%s\n' \
      "1eb04ad05ec96808eac3cb761ddb7fc0e17edb636deb3263ccb13d99f725ab8f  models/tiny-voca-arabic/model.onnx" \
      "c00789356049545702f7e42624b1bdef1b105c22c38832eaec364d4d5ea007cc  models/tiny-voca-arabic/model.json" \
      "75d2a6360725c7e0bbb238b5a950f621fb8e30b21ad7c65e91e0f36759bcb3ce  /tmp/catt-ed.zip" \
      | sha256sum -c - && \
    python -m zipfile -e /tmp/catt-ed.zip models/catt-ed && rm /tmp/catt-ed.zip

COPY third_party ./third_party
COPY app.py azure_voice.py kokoro_voice.py tinyvoca_voice.py synth_pipeline.py index.html desktop.html auth.py ./

EXPOSE 8001

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8001"]
