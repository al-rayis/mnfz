# AGENTS.md — Handoff & Engineering Guide for Mnfz

This document gives any AI coding agent (or developer) full context to continue building, debugging, and deploying **Mnfz** without re-discovering past decisions or pitfalls.

---

## 1. Project Snapshot

- **Product:** **Mnfz** — Paper-like bilingual (English LTR & Arabic RTL) PDF-to-speech audiobook reader with synchronized word-level highlighting, red highlighting pen + margin sticky notes, and zero-shot voice cloning.
- **Live Production URL:** https://mnfz.app since 27 Dec 2026, before that https://mnfz.tech (Cloudflare Worker proxy → Modal ASGI origin `https://al-rayis--mnfz.us-east.modal.run`)
- **GitHub Repository:** https://github.com/al-rayis/mnfz
- **Local Directory:** `/Users/rayis/SimpleTTS`
- **Git Remotes & Branch:**
  - Local active branch: `perf/synth-pipeline` (tracks `mnfz/main`)
  - Primary remote to push to: **`mnfz`** (`git push mnfz HEAD:main`)
  - (`origin` points to the legacy `SimpleTTS` repo — always push Mnfz changes to `mnfz HEAD:main`.)

---

## 2. File Map

| File / Directory | Purpose |
| :--- | :--- |
| `app.py` | FastAPI backend: PDF extraction & PyMuPDF page rendering (`/extract`, `/page-image/...`), lookahead TTS chunk synthesis (`/synthesize/chunks`, `/audio/{key}`), voice listing (`/voices`), voice-clone API (`/voice-clone/*`), Google OAuth (`/auth/google`, `/auth/me`), user docs/progress/preferences (`/user/*`), static asset serving (`/assets/{filename}`). |
| `index.html` | Single-file Material 3 Paper UI for Library & PDF Reader (Light default + Dark mode, EN LTR / AR RTL, mobile responsive `<=720px`, IndexedDB per-account library, Smart Search, Red Pen + Margin Sticky Notes, dual `<audio>` gapless player, Google OAuth redirect flow, animated wave logo). |
| `voice_studio.html` | Dedicated Voice Clone Studio (`/voice-studio`) for managing multiple voice profiles, tone/EQ/prosody controls, per-line script direction, waveform previews, and 48 kHz `-16 LUFS` MP3/WAV export. |
| `voice_clone.py` | Voice profile manager & dual-backend router: uses **Modal CUDA GPU** (`Qwen3TTSWorker`) when `MNFZ_MODAL_GPU_VOICE=1`, or local **Apple MLX** subprocess (`voice_clone_worker.py`) on macOS. Includes `warm_remote()` for `/voice-clone/warm`. |
| `voice_clone_worker.py` | Persistent JSON-line IPC worker running `Qwen3-TTS-12Hz-0.6B-Base-4bit` locally on Apple Silicon MLX + ZCR/RMS sibilant cleaner + FFmpeg DSP. |
| `auth.py` | Google ID token verification (`GOOGLE_CLIENT_ID`), HS256 JWT issuance (`JWT_SECRET`), and SQLite user/docs/progress/preferences store. |
| `synth_pipeline.py` | Multi-threaded lookahead TTS scheduler with cancellation & timeouts (`SYNTH_TIMEOUT_SECONDS`). |
| `tinyvoca_voice.py` | Offline Arabic MSA TTS (TinyVoca v2.1 ONNX + CATT diacritizer). |
| `modal_app.py` | Modal cloud deployment: CPU `web` (`@modal.asgi_app()`, 2 vCPU / 2 GB RAM, persistent `modal.Volume("mnfz-data")` at `/data`, `mnfz-secrets`) + scale-to-zero GPU `Qwen3TTSWorker` (`gpu=["L4", "A10G", "L40S", "T4"]`, `scaledown_window=300`). |
| `worker/modal_proxy.ts` | Cloudflare Worker proxying `mnfz.app` and `mnfz.tech` → Modal origin and 301-redirecting each `www.` to its apex. |
| `wrangler.modal.jsonc` | Wrangler config binding the mnfz.app and mnfz.tech custom domains (with www) to `mnfz-proxy`. |
| `static/` | Brand assets: `mnfz-logo.png`, `mnfz-logo-dark.png`, plus layered animated-wave assets (`mnfz-logo-text-{light,dark}.png`, `mnfz-logo-wave{1,2,3}-{light,dark}.png`). |
| `tests/` | Python unit tests (`python -m unittest discover -s tests`). |

---

## 3. Architecture & Runtime Modes

### Local Mode (macOS / Apple Silicon)
- Run locally:
  ```bash
  cd /Users/rayis/SimpleTTS
  .venv311/bin/uvicorn app:app --host 0.0.0.0 --port 8001 --reload
  ```
- Voice cloning runs 100% locally via `voice_clone_worker.py` (`~/.local/share/rayis-voice/venv/bin/python` + `~/.local/share/rayis-voice/qwen`, `HF_HUB_OFFLINE=1`).

### Cloud Mode (Modal + Cloudflare Workers)
- `web` container sets `MNFZ_MODAL_GPU_VOICE=1` and `SYNTH_TIMEOUT_SECONDS=120`.
- Selecting a cloned voice in `index.html` fires `POST /voice-clone/warm` → `Qwen3TTSWorker().ping.spawn()` to pre-warm the GPU container before the user hits Play.
- `Qwen3TTSWorker` uses `gpu=["L4", "A10G", "L40S", "T4"]` with `torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16` and `scaledown_window=300`.
- Secrets are stored in Modal secret **`mnfz-secrets`** (`GOOGLE_CLIENT_ID`, `JWT_SECRET`, `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`, `ADMIN_KEY`).

---

## 4. Design Conventions & Hard-Won Gotchas

Follow these rules when editing UI or backend code so existing features do not regress:

1. **Design System:**
   - Paper-like **Google Material Design 3** palette (`#F6F5F1` background, `#FFFEFA` surface, `#0B57D0` primary blue), **Light mode by default**, with Material Dark toggle (`#131314` / `#1E1F20` / `#8AB4F8`).
   - **English-first** (`lang="en"`, `dir="ltr"`). Language toggle (`English` / `العربية`) lives inside Settings (`#accessPanel`).
   - **Reading Setup (`#spInspector`)** is collapsed by default (`inspector-collapsed`) and toggled via voice-waveform icons.
   - **Voice Profiles** live in the **Voices** tab (`libraryFilter === 'voices'`), not cluttering the `All` home tab.
   - **Player Next / Prev (`←` / `→`)** steps **paragraph by paragraph** (`nextParagraph()` / `prevParagraph()`), crossing page boundaries smoothly.
   - **Distraction-Free PDF Mode (`body.reader-active`)** hides the top bar and left rail until edge hover on desktop.
   - **Animated Logo:** Only the 3 blue wave arcs animate on page load and hover (`mnfz-logo-wave{1,2,3}-{light,dark}.png`); the `Mnfz` text layer stays static (`prefers-reduced-motion` respected).

2. **Mobile Responsive (`@media (max-width: 720px)`):**
   - Single-column layout, compact topbar, horizontal scrollable nav strip, 2-column book grid, 2-row player, and Reading Setup as a bottom sheet.
   - Do not reintroduce fixed multi-column `.app` grid widths without overriding them inside `@media (max-width: 720px)`.

3. **Per-Account Privacy (IndexedDB):**
   - `listLibraryMeta()` scopes local books to `currentLibraryOwner()` (`'u' + _authUser.id`).
   - Legacy untagged entries (`owner == null`) are migrated once to `mnfz_legacy_claimed_by` so a second Google account on the same browser never sees the first account's books.

4. **Google OAuth on Mobile & Desktop:**
   - Uses custom OAuth redirect (`startGoogleLogin()` → `checkGoogleRedirect()`) with a `crypto.randomUUID()` fallback for older mobile WebViews and dual `localStorage`/`sessionStorage` nonce storage.
   - `worker/modal_proxy.ts` 301-redirects `www.mnfz.tech` → `https://mnfz.tech` so the OAuth origin always matches `https://mnfz.tech`.

5. **Known CSS / JS Traps:**
   - Keep `.app.library-mode #accessPanel:not(.open)` (never drop `:not(.open)`, or Settings breaks on the Library page).
   - Keep explicit `html[dir="rtl"]` anchoring for `#accessPanel` (`left: 16px !important; right: auto !important;`).
   - Keep `var` (not `let`) for `penModeActive`, `stickyNotes`, and `_penDrag` in `index.html` to avoid TDZ `ReferenceError` during `initSavedUiLang()`.
   - `app.py` validates `/assets/{filename}` with `re.fullmatch(r"mnfz-logo(-[a-z0-9]+)*\.png", safe_name)` — update this regex if adding new static asset names.

---

## 5. Deployment & Verification Runbook

### Run Unit Tests
```bash
cd /Users/rayis/SimpleTTS
.venv311/bin/python -m unittest discover -s tests
```

### Before a release that changes the database
```bash
B=~/mnfz-backups/predeploy-$(date +%Y%m%d-%H%M%S); umask 077; mkdir -p $B
/opt/homebrew/bin/modal volume get mnfz-data mnfz_users.db $B/mnfz_users.db     # also -wal / -shm if listed
/opt/homebrew/bin/modal app history mnfz | head -5                              # note the running version
```
Rehearse on a copy: `python -m migrations migrate <copy.db>`. Migrations are additive and leave `<db>.pre-vN.bak`.

### Rollback
- Code: `modal app rollback` is **not available on the current Modal plan** (tried 27 Dec 2026). Check out the earlier commit in a
  clean worktree, bump `BUILD_ID` and deploy it. Version 72 (commit `a419b91`) is the last one before the
  redesign. Older code restores secret links and deletes the oldest PDF past 25 books, so prefer a fix forward.
- Switches, without new code (add to the `mnfz-secrets` secret and redeploy): `MNFZ_FEATURE_SUGGEST=0` pauses
  assistant writes, `MNFZ_FEATURE_MARGINS=0` gives the plain notes list, `MNFZ_FEATURE_FOLLOW=1` enables Follow,
  `MNFZ_FEATURE_COLLECT=0` removes saving many ideas at once, `MNFZ_FEATURE_SHARE=0` removes word meanings, authors and
  "only what is new" from what assistants read.

### Durability
On Modal, `durability.py` commits the volume before a write is acknowledged. Keep it installed in `modal_app.py`.

### Deploy to Modal (Production)
> **Critical Modal Gotcha:** When you only edit mounted files (`index.html`, `voice_studio.html`, `static/*`), Modal can report `Deployment skipped: no changes detected!` and keep serving old containers. **Always bump `BUILD_ID` at the top of `modal_app.py`** before deploying!

```bash
cd /Users/rayis/SimpleTTS
/opt/homebrew/bin/modal deploy modal_app.py
```

Verify live deployment:
```bash
curl -sI -A "Mozilla/5.0" https://mnfz.app/ | head -n 5
curl -s -A "Mozilla/5.0" https://mnfz.app/voice-clone/state | head -c 200; echo
```

### Addresses
- `mnfz-proxy` serves both mnfz.app and mnfz.tech. It must stay on mnfz.tech: connected assistants, the browser extension and old
  book links still use that address. `MNFZ_TECH` in `wrangler.modal.jsonc` is `moved` since 27 Dec 2026; `reader` puts the reader back
  on mnfz.tech. `moved` means (reader links go to mnfz.app, the rest to the `TECH_SITE` Worker). `worker/move_page.ts` carries browser-stored data across.
- The proxy names the incoming address in `X-Mnfz-Host`. Do not rely on `X-Forwarded-Host`: Modal replaces it.

### Deploy Cloudflare Worker (Only if `worker/modal_proxy.ts` or `wrangler.modal.jsonc` changes)
```bash
cd /Users/rayis/SimpleTTS
npx wrangler deploy -c wrangler.modal.jsonc
```

### The two sites, and leaving Modal
- `sites/` is the source of mnfz.tech and mnfz.org. The Cloudflare copy with the real contact address is `/Users/rayis/mnfz-sites`: bring every change here too.
- `deploy/setup.sh` runs everything on one Linux server, reusing `worker/modal_proxy.ts` and `sites/contact.mjs`. See `deploy/README.md`. A new `os.environ` setting in the app also needs a line in `deploy/compose.yaml`.

### Push to GitHub
```bash
cd /Users/rayis/SimpleTTS
git status -sb
git add <files>
git commit -m "<clear message>"
git push mnfz HEAD:main
```

---

## Desktop apps (release `desktop-v1.0.0-preview.1`, unsigned)

- Mac: `python3 macos/build.py` on Apple Silicon, then upload the ZIP and `.sha256` with `gh release upload <tag> ... -R al-rayis/mnfz`.
- Windows: `.github/workflows/windows.yml` builds, installs, tests (including cloned speech) and attaches the installer to the release. It runs on pushes to `codex/desktop-release` that touch `windows/**` or the workflow. The upload step names the tag: change it for a new release.
- Download links live in `modal_app.py` (`RELEASE`, `MNFZ_*_DOWNLOAD_URL`). Changes to `app.py`/`desktop.html` need `modal deploy` with a new `BUILD_ID`.
- Keep model downloads pinned to a revision that matches `macos/models.sha256`; upstream Piper voices are retrained in place. `Dockerfile` and `modal_app.py` still fetch Piper from `main`.
- Keep the cloud `web` function at `max_containers=1`: the PDF page cache is in process memory.

---

## 6. Security & Hygiene Rules

- **Never commit** `.env`, `.dev.vars`, `mnfz_users.db`, `voice_clones/`, `audio_cache/`, or any OAuth/API credentials.
- Always check `git status` before committing.
- Never print secret values in logs, code, or chat responses.

## Redesign modules
- Server: `anchors.py` (word order and geometry), `identity.py` (sessions, grants), `agent_web.py` (OAuth, pairing, MCP, HTTP),
  `agent_tools.py` (one tool registry), `sync.py`, `migrations.py`, `errors.py`, `consent_pages.py`.
  A new module must be added to `modal_app.py`, `Dockerfile` and `macos/build.py` (`tests/test_packaging.py` checks).
- Answers to reader notes: an `anchored_notes` row with `kind='answer'` and `parent_id` = the reader's note; links live in
  `geometry_json.resources`. Tools `mnfz_read_notes` and `mnfz_answer_note`; page code in `static/ui/answers.js`. No migration.
  Try it with `tests/make_scenarios.py`.
- Assistants sharing a book: `mnfz_kg_save_many` runs the same checks as the single tools and hands failed items back
  under `held`. `mnfz_kg_query` with `since_seq` returns only what changed. A new built-in category or connection type
  needs a line in `MEANINGS`. No migration.
- Reading features: `static/ui/reading.js` (Text view, sentence panel, suggestions, listening focus, Continue). Pauses live in
  `grant_pauses`, never in `agent_grants`: older code inserts into that table by position.
- Web: `static/ui/{shell,connect,reader,answers,sync,mnjm,touch,reading,i18n}.js` and `.css`, loaded after the main script in `index.html`.
- Tests: `bash scripts/test.sh` (disposable storage) and `npx playwright test` (Chromium and WebKit).
- Assistants connect by OAuth or device pairing only. Never add secret-bearing URLs.

### Read together (trial, off)
- `together.py`, `together.html`, `static/ui/together*.{js,css}`, migration 6. `MNFZ_FEATURE_TOGETHER=1` turns it on.
- `together.member()` is the only gate; call it first in every new route. Never return a `user_id`, email or `doc_id` to members.
- An assistant in a shared book holds `identity.TOGETHER_SCOPE` and nothing else. Do not let one connection combine it with library access:
  another person's note could then talk the assistant into revealing its owner's books.
- Live news is a short question every 2.5 to 8 seconds, only while the page is visible, touched in the last three minutes, and either someone
  else is there or something was said in the last minute. Someone alone asks when they touch the page. Do not replace it with a held-open
  connection: the web container takes 20 requests at once and is paid for as long as one is open.
- Browser test: `MNFZ_FEATURE_TOGETHER=1 npx playwright test together`.
