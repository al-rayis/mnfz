<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="static/mnfz-logo-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="static/mnfz-logo.png">
    <img alt="Mnfz" src="static/mnfz-logo.png" width="260">
  </picture>
</p>

<h3 align="center">Paper-Like Bilingual PDF-to-Speech Reader &amp; Local Voice Cloning Studio</h3>

<p align="center">
  Read any English or Arabic PDF aloud with synchronized word-level highlighting, distraction-free margin sticky notes, and 100% local zero-shot voice cloning on Apple Silicon.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0B57D0.svg?style=flat-square" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11 | 3.12">
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Apple%20MLX-Qwen3--TTS%200.6B-1F1F1F?style=flat-square&logo=apple&logoColor=white" alt="Apple MLX">
  <img src="https://img.shields.io/badge/Languages-English%20%7C%20%D8%A7%D9%84%D8%B9%D8%B1%D8%A8%D9%8A%D8%A9%20RTL-0B57D0?style=flat-square" alt="Bilingual English and Arabic RTL">
</p>

---

## Overview

**Mnfz** is a calm, editorial PDF audiobook reader designed for deep focus, accessibility, and privacy. It pairs a **paper-like Google Material Design 3** interface with a low-latency lookahead speech synthesis pipeline so you can open any PDF, click any word, and listen with real-time synchronized word and sentence highlighting—using fast offline voices or your own locally cloned voice.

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

## Architecture

```text
┌──────────────────────────────────────────────────────────────────────────┐
│  Browser UI (index.html + voice_studio.html)                             │
│  • Material 3 Paper Shell (Light/Dark, EN LTR / AR RTL)                  │
│  • Continuous PDF Viewer + Word Overlay + Red Pen & Margin Sticky Notes  │
│  • Lookahead Audio Pipeline (dual <audio> gapless switching + prefetch)  │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │ HTTP / JSON / Audio Streams
┌───────────────────────────────▼──────────────────────────────────────────┐
│  FastAPI Server (app.py)                                                 │
│  • PyMuPDF PDF extraction & crisp page rasterization (/extract, /page)   │
│  • Multi-Engine TTS Router (/voices, /synthesize, /synthesize/chunks)    │
│      ├── Piper TTS (fast offline CPU — English & Arabic)                 │
│      ├── TinyVoca ONNX (offline Arabic MSA + CATT diacritizer)           │
│      ├── Kokoro / Azure Speech (optional neural voices)                  │
│      └── Local Voice Clone Manager (voice_clone.py)                      │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │ Persistent JSON-Line IPC
┌───────────────────────────────▼──────────────────────────────────────────┐
│  Apple MLX Voice Worker (voice_clone_worker.py)                          │
│  • Qwen3-TTS 0.6B (4-bit, HF_HUB_OFFLINE=1) on Apple Silicon Metal GPU   │
│  • Automatic ZCR/RMS leading-sibilant cleaner + FFmpeg DSP / mastering   │
└──────────────────────────────────────────────────────────────────────────┘
```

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
