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
