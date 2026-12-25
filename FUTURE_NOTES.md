# Mnfz — Future Notes & Product Ideas

A running list of planned UX polish and feature ideas for future iterations.

---

## Account & Profile Settings
- **Status button in account profile settings:** Add a status indicator/button inside the account profile settings menu (for example, showing account/sync status or a quick status toggle).
- **Mnfz logo on the Sign-in / Sign-up pop-up:** Display the Mnfz logo (light/dark adaptive) at the top of the Sign in with Google pop-up modal when clicking Login / Sign in.

## Reading Experience & Delightful Animations
*(All animations should respect `prefers-reduced-motion` and the in-app Reduce Motion setting.)*

- **Reading-start animation:** Add a subtle, welcoming transition/animation when a reader starts playing or opens a PDF to begin reading.
- **Scroll progress percentage bar with toggleable "eaten apple" animation:**
  - Show a reading progress percentage bar as the user scrolls down through a PDF.
  - Allow the user to switch the progress indicator between a standard percentage bar and a playful **apple animation** that gradually gets eaten bite by bite as you scroll further down the document.
- **Red highlighting pen animation:** Add a smooth ink-stroke / pen-sweep animation when highlighting words with the red highlighting pen (`H`), so marking up a PDF feels tactile and responsive.

## Performance & Large PDFs (200+ Pages)
- **Page loading indicator:** Show a subtle loading shimmer or spinner inside unrendered PDF pages so users immediately see progress when jumping to a far page (e.g. page 100 of a 200+ page PDF).
- **Faster page jumping & rendering on large PDFs:** Investigate and speed up jumping/scrolling suddenly to deep pages (like page 100):
  - *Likely causes in current code:* `IntersectionObserver` triggers `/page-image` requests for every page scrolled past on the way down, saturating the browser's connection limit and queuing behind `app.py`'s single `_fitz_lock` (which also re-opens `fitz.open(stream=pdf_bytes)` on every page request).
  - *Ideas to explore:* debounce fast-scroll rendering so only the settled viewport page + neighbors load first, cancel stale off-screen page fetches, reuse open `fitz.Document` handles (or render via client-side PDF.js), and serve lighter WebP/JPEG or progressive low-res-then-Retina previews.

## Offline Socratic Study Buddy (In-Reader AI Harness)
- **Goal:** A calm, distraction-free Study Buddy side panel right next to the PDF reader that helps students read, brainstorm, and verify what they understand—**thinking critically and asking guiding questions instead of giving away direct answers**—without leaving Mnfz.
- **Socratic Critical-Thinking Harness:**
  - Never give direct quiz/homework answers; ask one focused guiding question at a time anchored to the active paragraph and the user's yellow sticky notes.
  - Progressive hint ladder (Hint 1: nudge → Hint 2: clue → Hint 3: step-by-step breakdown) only when the student is stuck.
  - Optional future upgrade: lightweight LoRA fine-tune (~20 MB adapter) trained on English & Arabic Socratic dialogues.
- **Reader Context & Tools (inside the harness):**
  - `get_current_paragraph()` — active page/paragraph context
  - `get_sticky_notes()` — access to the user's yellow sticky notes & red-pen highlights
  - `search_pdf(query)` — search across the open PDF to connect earlier concepts
  - `jump_to_page(n)` — guide the student back to an earlier definition/page
  - `draft_sticky_note(quote, text)` — propose a note saved only with 1-click user approval
- **Selectable Offline Model Tiers (Desktop, 1-click on-demand download, SHA-256 verified, not bundled in the base installer):**
  - **Default / Lite (~1.1 GB, e.g. `Qwen3-1.7B` Q4_K_M):** Lowest footprint while still strong in English & Arabic; runs smoothly on low-capability 8 GB RAM laptops.
  - **Smart / Upgraded (~2.5 GB, e.g. `Qwen3-4B` Q4_K_M):** Optional 1-click offline upgrade for deeper critical reasoning on 16 GB RAM devices.
  - **Pro / High Intelligence (~4.9 GB, e.g. `Qwen3-8B` Q4_K_M):** Optional offline upgrade for Apple Silicon / higher-RAM machines.
- **External / Cloud Provider Support (same harness, user switches anytime):**
  - **Local Ollama / LM Studio** (`localhost:11434`) for users who already run local models.
  - **Bring Your Own API Key (BYOK)** stored locally in the browser/app for **Gemini** (includes free API tier), **Claude**, and **ChatGPT / OpenAI**.
- **Build Phases:**
  - **Phase 1:** Collapsible Study Buddy side panel + Socratic harness + PDF/Notes context tools + provider/model picker (BYOK Gemini/Claude/OpenAI + Ollama).
  - **Phase 2:** Built-in `llama.cpp` offline runtime + 1-click downloadable Lite/Smart/Pro offline model manager in the Mac & Windows desktop apps.
