<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="static/mnfz-logo-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="static/mnfz-logo.png">
    <img alt="Mnfz" src="static/mnfz-logo.png" width="260">
  </picture>
</p>

<h3 align="center">Paper-Like Bilingual PDF-to-Speech Reader &amp; Zero-Shot Voice Cloning Studio</h3>

<p align="center">
  Read any English or Arabic PDF aloud with synchronized word-level highlighting, distraction-free margin sticky notes, and zero-shot voice cloning — locally on Apple Silicon (MLX) or serverless in the cloud on Modal (NVIDIA L4 GPU).
</p>

<p align="center">
  <a href="https://mnfz.app"><img src="https://img.shields.io/badge/Live%20App-mnfz.app-0B57D0?style=flat-square&logo=cloudflare&logoColor=white" alt="Live App: mnfz.app"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0B57D0.svg?style=flat-square" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11 | 3.12">
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Modal-Serverless%20L4%20GPU-76B900?style=flat-square&logo=nvidia&logoColor=white" alt="Modal Serverless L4 GPU">
  <img src="https://img.shields.io/badge/Apple%20MLX-Qwen3--TTS%200.6B-1F1F1F?style=flat-square&logo=apple&logoColor=white" alt="Apple MLX">
  <img src="https://img.shields.io/badge/Languages-English%20%7C%20%D8%A7%D9%84%D8%B9%D8%B1%D8%A8%D9%8A%D8%A9%20RTL-0B57D0?style=flat-square" alt="Bilingual English and Arabic RTL">
</p>

<p align="center">
  <strong>Live Deployment:</strong> <a href="https://mnfz.app">mnfz.app</a> · <a href="https://al-rayis--mnfz.us-east.modal.run">Modal Origin</a>
</p>

---

## Overview

**Mnfz** is a calm, editorial PDF audiobook reader designed for deep focus, accessibility, and privacy. It pairs a **paper-like Google Material Design 3** interface with a low-latency lookahead speech synthesis pipeline so you can open any PDF, click any word, and listen with real-time synchronized word and sentence highlighting—using fast offline voices or your own locally cloned voice.

### Mnfz for Mac

Choose **Download for Mac** in the library or visit `/desktop` to choose between the browser and the offline app. The download appears once a release is configured. The Mac app includes its own reader and voice models. It keeps a separate library and works without a Google account. See [building and releasing the Mac app](macos/README.md).


### Key Highlights

- **Synchronized Word-Level PDF Reading:** Server-rendered sharp PDF pages (`PyMuPDF`) with interactive word overlays, live sentence + word tracking, gapless lookahead audio prefetching, and paragraph-by-paragraph transport (`←` / `→`).
- **100% Local Zero-Shot Voice Cloning (Apple MLX):** Record a 10–14 second calibration clip (or upload an audio sample) to create multiple named voice profiles powered by **Qwen3-TTS 0.6B (4-bit)** locally on Apple Silicon—with zero cloud uploads and automatic leading-sibilant cleanup.
- **Dedicated Voice Clone Studio (`/voice-studio`):** Fine-tune saved voice profiles with tone presets, speed, pitch shift, warmth/clarity EQ, temperature, top-p/top-k, repetition penalty, per-line seed re-rolling, waveform previews, and 48 kHz `-16 LUFS` MP3/WAV export.
- **Distraction-Free Reading Mode:** Opening a PDF automatically hides both the top search bar and the left library rail so the page fills the screen; hover near the top or side edge to reveal them smoothly.
- **Red Highlighting Pen & Paper Margin Sticky Notes (`H`):** Click or drag across any words on a PDF page with the fine red highlighter pen to paint translucent red highlights and attach auto-saving sticky notes along the margin.
- **Smart Search (Library + In-PDF):** Search across your books and saved voice profiles from the Library, or search directly inside an open PDF with live match counts (`1 / 5`), highlights, and `Enter` / `Shift+Enter` jumping.
- **Bilingual English & Arabic (Full RTL):** English-first by default with a **Language** (`English` / `العربية`) switcher in Settings, complete right-to-left layout mirroring, automatic per-paragraph language detection (`Auto — Match Text Language`), and offline Arabic voices (**TinyVoca** + **Piper**).
- **Focus & Accessibility Tools (`A`):** High Contrast mode, ADHD Focus Mode (dims inactive pages), mouse-tracking Reading Guide, Reduce Motion, and an Extracted Readable Transcript drawer with scalable text size.

---

## Screenshots

### Paper-Like Material 3 Library
Clean, uncluttered paper surfaces with light mode by default, Google Material 3 dark mode support, and instant search across books and voice profiles.

<p align="center">
  <img src="docs/screenshots/library.png" alt="Mnfz Library View" width="920">
</p>

### Distraction-Free PDF Reader with Red Pen & Margin Sticky Notes
Auto-hiding top bar and left rail, translucent red highlighting pen (`H`), warm paper margin sticky notes, and paragraph-level playback controls.

<p align="center">
  <img src="docs/screenshots/reader-sticky-notes.png" alt="Mnfz PDF Reader with Red Highlighting Pen and Margin Sticky Notes" width="920">
</p>

### Voice Clone Studio (`/voice-studio`)
Manage multiple saved local voice profiles, tune prosody and EQ, direct scripts line by line, and export broadcast-mastered MP3 or WAV audio.

<p align="center">
  <img src="docs/screenshots/voice-studio.png" alt="Mnfz Voice Clone Studio" width="920">
</p>

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend UI** | Vanilla HTML5 / CSS3 / ES6 (`index.html`, `voice_studio.html`), Google Material Design 3 paper palette (Light & Dark), full English LTR & Arabic RTL layout mirroring, Web Audio / dual `<audio>` gapless lookahead player |
| **Backend API** | **Python 3.11+**, **FastAPI**, **Uvicorn / ASGI**, SQLite (`auth.py`) |
| **PDF Engine** | **PyMuPDF (`fitz`)** for word-level bounding boxes, paragraph extraction, and high-DPI page rasterization |
| **Offline CPU TTS** | **Piper TTS** (ONNX — English `en_US-lessac-medium` & Arabic `ar_JO-kareem-medium`), **TinyVoca Arabic v2.1** (ONNX) + **CATT** Arabic diacritizer, optional **Kokoro** / **Azure Speech** |
| **Zero-Shot Voice Cloning** | **Qwen3-TTS 12Hz 0.6B Base** — runs locally via **Apple MLX (`mlx-audio`, 4-bit)** on Apple Silicon Metal GPU, or in the cloud via **PyTorch + `qwen-tts` (`bfloat16`)** on serverless **NVIDIA L4** CUDA GPUs |
| **Audio DSP & Mastering** | **FFmpeg**, **SoX**, `soundfile`, `numpy` — leading-sibilant cleanup, pitch/speed shaping, warmth/clarity EQ, and 48 kHz `-16 LUFS` MP3/WAV mastering |
| **Cloud & Serverless GPU** | **Modal** (`modal_app.py`) — decoupled CPU web container (`@modal.asgi_app()`) + scale-to-zero NVIDIA L4 GPU class (`Qwen3TTSWorker`) + persistent `modal.Volume` |
| **Edge Routing & Custom Domain** | **Cloudflare Workers** (`worker/modal_proxy.ts` + `wrangler.modal.jsonc`) providing free HTTPS custom domain routing for `https://mnfz.app` and `https://www.mnfz.app` |

---

## Architecture

```text
┌──────────────────────────────────────────────────────────────────────────┐
│  Cloudflare Edge Worker (worker/modal_proxy.ts — https://mnfz.app)      │
│  • Free HTTPS & DNS proxy forwarding requests to Modal ASGI origin       │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │ HTTPS
┌───────────────────────────────▼──────────────────────────────────────────┐
│  Browser UI (index.html + voice_studio.html)                             │
│  • Material 3 Paper Shell (Light/Dark, EN LTR / AR RTL)                  │
│  • Continuous PDF Viewer + Word Overlay + Red Pen & Margin Sticky Notes  │
│  • Lookahead Audio Pipeline (dual <audio> gapless switching + prefetch)  │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │ HTTP / JSON / Audio Streams
┌───────────────────────────────▼──────────────────────────────────────────┐
│  FastAPI Server (app.py — Local or Modal CPU Container: 2 vCPU / 2 GB)   │
│  • PyMuPDF PDF extraction & crisp page rasterization (/extract, /page)   │
│  • Persistent Storage (local disk or Modal Volume "mnfz-data" at /data)  │
│  • Multi-Engine TTS Router (/voices, /synthesize, /synthesize/chunks)    │
│      ├── Piper TTS (fast offline CPU — English & Arabic)                 │
│      ├── TinyVoca ONNX (offline Arabic MSA + CATT diacritizer)           │
│      ├── Kokoro / Azure Speech (optional neural voices)                  │
│      └── Voice Clone Manager (voice_clone.py)                            │
└───────────────┬──────────────────────────────────────┬───────────────────┘
                │ Local Mode (macOS)                   │ Cloud Mode (MNFZ_MODAL_GPU_VOICE=1)
                │ Persistent JSON-Line IPC             │ Modal RPC (modal.Cls.from_name)
┌───────────────▼───────────────────────┐  ┌───────────▼───────────────────────────────────┐
│  Apple MLX Worker                     │  │  Modal GPU Worker (Qwen3TTSWorker)            │
│  (voice_clone_worker.py)              │  │  (modal_app.py — NVIDIA L4, bfloat16)         │
│  • Qwen3-TTS 0.6B 4-bit (Metal GPU)   │  │  • Qwen/Qwen3-TTS-12Hz-0.6B-Base pre-cached   │
│  • ZCR/RMS cleanup + FFmpeg DSP       │  │  • Scales to $0 after 120s idle + FFmpeg DSP  │
└───────────────────────────────────────┘  └───────────────────────────────────────────────┘
```

---

## Cloud Deployment (Modal + Cloudflare Workers)

Mnfz is deployed in production on **Modal** with a split CPU/GPU serverless architecture so regular PDF reading and Piper/TinyVoca synthesis cost almost nothing, while zero-shot voice cloning spins up an **NVIDIA L4 GPU** on demand and automatically scales back to **$0** after 120 seconds of inactivity.

### How `modal_app.py` Is Structured

1. **`web` (`@modal.asgi_app()`, 2 vCPU / 2 GB RAM):**
   - Runs `app.py` on Debian Slim (Python 3.11) with `ffmpeg`, `Piper` (EN & AR), `TinyVoca v2.1`, and the `CATT` Arabic diacritizer baked directly into the container image for fast cold starts.
   - Mounts a persistent **`modal.Volume("mnfz-data")`** at `/data` to store user voice profiles (`voice_clones/`) and the SQLite database across container restarts.
   - Sets `MNFZ_MODAL_GPU_VOICE=1` so `voice_clone.py` automatically dispatches voice-cloning requests to `Qwen3TTSWorker` instead of looking for a local Apple MLX worker.
2. **`Qwen3TTSWorker` (`@app.cls(gpu="L4", scaledown_window=120)`):**
   - Pre-downloads `Qwen/Qwen3-TTS-12Hz-0.6B-Base` into the GPU image at build time and loads it in `bfloat16` via `@modal.enter()`.
   - Receives reference audio bytes + text + studio DSP parameters from `web`, synthesizes the cloned speech on CUDA, applies FFmpeg post-processing, and returns mastered WAV/MP3 audio.
   - Scales down to zero GPUs after 2 minutes idle (`scaledown_window=120`), fitting comfortably inside Modal's free `$30/month` Starter tier credits.
3. **Custom Domain Proxy (`worker/modal_proxy.ts` + `wrangler.modal.jsonc`):**
   - A lightweight Cloudflare Worker proxies `https://mnfz.app` and `https://www.mnfz.app` to the Modal ASGI endpoint (`al-rayis--mnfz.us-east.modal.run`) with automatic TLS and zero extra monthly cost.

### Deploy Your Own Instance

```bash
# 1. Authenticate with Modal and deploy both CPU web app + L4 GPU worker
pip install modal
modal setup
modal deploy modal_app.py

# 2. (Optional) Bind a custom domain via Cloudflare Workers
npx wrangler deploy -c wrangler.modal.jsonc
```

### Move to Another Provider

[`deploy/setup.sh`](deploy/README.md) puts the reader and both sites (`sites/`) on one ordinary Linux server from any company. Voice cloning still needs a GPU.

---

## Quick Start

### Prerequisites

- **Python 3.11+** (3.12 recommended for the optional Apple MLX voice cloning worker)
- **`ffmpeg`** installed on `PATH` (e.g., `brew install ffmpeg` on macOS)
- **Apple Silicon Mac** (optional, required only for local MLX Qwen3-TTS voice cloning; Piper & TinyVoca run on any CPU)

### 1. Clone & Install

```bash
git clone https://github.com/al-rayis/mnfz.git
cd mnfz

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Run Locally

```bash
uvicorn app:app --host 0.0.0.0 --port 8001 --reload
```

Open **http://localhost:8001/** for the Library & PDF Reader, or **http://localhost:8001/voice-studio** for the Voice Clone Studio.

### 3. Optional: Enable Local Apple MLX Voice Cloning

If you have an Apple Silicon Mac with `mlx-audio` and the `Qwen3-TTS-12Hz-0.6B-Base-4bit` weights cached locally:

- Point `VOICE_CLONE_PYTHON` to your MLX Python environment (defaults to `~/.local/share/rayis-voice/venv/bin/python`)
- Point `VOICE_CLONE_MODEL_DIR` to your local Qwen3-TTS weights directory (defaults to `~/.local/share/rayis-voice/qwen`)
- Voice profiles are stored locally under `voice_clones/` (gitignored by default so personal voice recordings never leave your machine).

### 4. Run Tests

```bash
python -m unittest discover -s tests
```

---

## Reading

- **Page or Text:** the printed page, or the same words reflowed at the size you choose (Aa).
- **Tap a sentence** to listen, highlight, add a note or ask. A double tap plays from that word.
- **Listening focus** fades the other sentences while you listen.
- **Home** offers your last book and the sentence where you stopped.

## Connecting an assistant

One entry, "Connect an Assistant" (ربط مساعد). Assistants use OAuth over MCP (`https://mnfz.app/mcp`), private device
pairing over HTTP, a browser session, or a text brief you copy and import. The reader picks the books and permissions,
assistant marks are suggestions until verified, and access can be removed at any time. Addresses never contain a secret.

## Keyboard Shortcuts

| Key | Action |
| :--- | :--- |
| `Space` | Play or Pause |
| `←` / `→` | Previous or Next Paragraph |
| `↑` / `↓` | Adjust playback speed by `0.1×` |
| `H` | Toggle Red Highlighting Pen & Margin Sticky Notes |
| `N` | Record a spoken voice note |
| `A` | Open Settings (Language, Contrast, Focus Mode, Reading Guide) |
| `G` | Toggle Reading Guide line |
| `F` | Toggle Focus Mode |
| `S` / `Esc` | Exit Pen Mode or Stop playback & clear highlights |
| `?` | Show keyboard shortcuts |

---

## Responsible Use & Privacy

- All local voice profiles and reference recordings remain strictly on your device (`HF_HUB_OFFLINE=1`, `voice_clones/` excluded from Git).
- Voice cloning is intended solely for cloning your **own** voice or voices for which you have explicit permission.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
