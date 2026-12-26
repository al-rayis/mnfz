/* Mnfz Chrome Extension — Webpage Reader, Synchronized Highlighting & Floating M3 Player */
(() => {
  if (window.__mnfzExtLoaded) return;
  window.__mnfzExtLoaded = true;

  const SPEEDS = [0.85, 1.0, 1.25, 1.5, 1.75, 2.0];
  const state = {
    chunks: [],        // [{ text, el }]
    index: 0,
    playing: false,
    paused: false,
    loading: false,
    speed: 1.0,
    showSelectionPill: true,
    audio: null,
    cache: new Map(),  // chunkIndex -> Promise<audioDataUrl>
    runId: 0,
    activeEl: null,
  };

  let playerEl = null;
  let selPillEl = null;
  let lastSelectedText = "";

  // Load saved speed & selection pill preference
  chrome.runtime.sendMessage({ type: "MNFZ_GET_SETTINGS" }, res => {
    if (res && res.ok && res.settings) {
      state.speed = Number(res.settings.speed) || 1.0;
      state.showSelectionPill = res.settings.showSelectionPill !== false;
      updatePlayerUI();
    }
  });

  chrome.storage.onChanged.addListener(changes => {
    if (changes.speed && changes.speed.newValue) {
      state.speed = Number(changes.speed.newValue) || 1.0;
      if (state.audio) state.audio.playbackRate = state.speed;
      updatePlayerUI();
    }
    if (changes.showSelectionPill) {
      state.showSelectionPill = changes.showSelectionPill.newValue !== false;
      if (!state.showSelectionPill && selPillEl) selPillEl.style.display = "none";
    }
  });

  function splitIntoChunks(text, el, maxChars = 420) {
    const clean = String(text || "").replace(/\s+/g, " ").trim();
    if (!clean) return [];
    if (clean.length <= maxChars) return [{ text: clean, el }];
    const sentences = clean.match(/[^.!?؟\n]+[.!?؟]?/g) || [clean];
    const out = [];
    let buf = "";
    for (const s of sentences) {
      const piece = s.trim();
      if (!piece) continue;
      if ((buf + " " + piece).trim().length <= maxChars) {
        buf = (buf + " " + piece).trim();
      } else {
        if (buf) out.push({ text: buf, el });
        if (piece.length > maxChars) {
          for (let i = 0; i < piece.length; i += maxChars) {
            out.push({ text: piece.slice(i, i + maxChars).trim(), el });
          }
          buf = "";
        } else {
          buf = piece;
        }
      }
    }
    if (buf) out.push({ text: buf, el });
    return out;
  }

  function isElementVisible(el) {
    if (!el || el.closest("nav, header, footer, aside, script, style, noscript, [aria-hidden='true'], #mnfz-ext-player, #mnfz-ext-sel-pill")) {
      return false;
    }
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function extractPageChunks() {
    const root =
      document.querySelector("article") ||
      document.querySelector("main") ||
      document.querySelector('[role="main"]') ||
      document.body;
    const nodes = root.querySelectorAll("h1, h2, h3, p, blockquote, li");
    const chunks = [];
    const seen = new Set();
    for (const node of nodes) {
      if (!isElementVisible(node)) continue;
      // Avoid double-reading nested paragraphs inside li/blockquote
      if (node.tagName === "LI" && node.querySelector("p")) continue;
      const txt = (node.innerText || "").replace(/\s+/g, " ").trim();
      if (txt.length < 18 && !/^H[1-3]$/.test(node.tagName)) continue;
      if (txt.length < 3 || seen.has(txt)) continue;
      seen.add(txt);
      chunks.push(...splitIntoChunks(txt, node));
      if (chunks.length >= 250) break;
    }
    if (!chunks.length) {
      const fallback = (document.body.innerText || "").replace(/\s+/g, " ").trim().slice(0, 6000);
      chunks.push(...splitIntoChunks(fallback, null));
    }
    return chunks;
  }

  function clearHighlight() {
    if (state.activeEl) {
      state.activeEl.classList.remove("mnfz-ext-reading");
      state.activeEl = null;
    }
  }

  function highlightChunkEl(el) {
    clearHighlight();
    if (!el || !document.contains(el)) return;
    state.activeEl = el;
    el.classList.add("mnfz-ext-reading");
    const r = el.getBoundingClientRect();
    if (r.top < 70 || r.bottom > window.innerHeight - 110) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  function fetchChunkAudio(idx) {
    if (idx < 0 || idx >= state.chunks.length) return null;
    if (state.cache.has(idx)) return state.cache.get(idx);
    const p = new Promise((resolve, reject) => {
      chrome.runtime.sendMessage(
        { type: "MNFZ_SYNTHESIZE", text: state.chunks[idx].text },
        res => {
          if (chrome.runtime.lastError) {
            reject(new Error(chrome.runtime.lastError.message));
            return;
          }
          if (!res || !res.ok || !res.audioDataUrl) {
            reject(new Error((res && res.error) || "Synthesis failed"));
            return;
          }
          resolve(res.audioDataUrl);
        }
      );
    });
    state.cache.set(idx, p);
    return p;
  }

  function stopPlayback(hidePlayer = false) {
    state.runId++;
    state.playing = false;
    state.paused = false;
    state.loading = false;
    if (state.audio) {
      try {
        state.audio.pause();
        state.audio.src = "";
      } catch (_) {}
      state.audio = null;
    }
    clearHighlight();
    if (hidePlayer && playerEl) {
      playerEl.classList.remove("open");
    } else {
      updatePlayerUI("Stopped");
    }
  }

  async function playIndex(idx) {
    if (!state.chunks.length) return;
    if (idx < 0) idx = 0;
    if (idx >= state.chunks.length) {
      stopPlayback(false);
      updatePlayerUI("Finished");
      return;
    }

    const myRun = ++state.runId;
    if (state.audio) {
      try { state.audio.pause(); } catch (_) {}
      state.audio = null;
    }
    state.index = idx;
    state.playing = true;
    state.paused = false;
    state.loading = true;
    ensurePlayer();
    playerEl.classList.add("open");
    highlightChunkEl(state.chunks[idx].el);
    updatePlayerUI("Synthesizing…");

    // Pre-fetch next chunk in background for gapless reading
    if (idx + 1 < state.chunks.length) {
      fetchChunkAudio(idx + 1).catch(() => {});
    }

    try {
      const dataUrl = await fetchChunkAudio(idx);
      if (myRun !== state.runId) return;
      state.loading = false;
      const audio = new Audio(dataUrl);
      audio.playbackRate = state.speed;
      state.audio = audio;
      audio.onended = () => {
        if (myRun !== state.runId) return;
        playIndex(idx + 1);
      };
      audio.onerror = () => {
        if (myRun !== state.runId) return;
        state.playing = false;
        updatePlayerUI("Audio playback error");
      };
      updatePlayerUI("Reading with Mnfz");
      await audio.play();
    } catch (err) {
      if (myRun !== state.runId) return;
      state.loading = false;
      state.playing = false;
      state.cache.delete(idx);
      updatePlayerUI(err.message || "Could not reach Mnfz");
    }
  }

  function togglePlayPause() {
    if (!state.chunks.length) {
      startReadingPage();
      return;
    }
    if (state.loading) return;
    if (state.audio) {
      if (state.audio.paused) {
        state.audio.playbackRate = state.speed;
        state.audio.play();
        state.playing = true;
        state.paused = false;
        updatePlayerUI("Reading with Mnfz");
      } else {
        state.audio.pause();
        state.playing = false;
        state.paused = true;
        updatePlayerUI("Paused");
      }
    } else {
      playIndex(state.index);
    }
  }

  function cycleSpeed() {
    const i = SPEEDS.findIndex(s => Math.abs(s - state.speed) < 0.05);
    state.speed = SPEEDS[(i + 1) % SPEEDS.length];
    if (state.audio) state.audio.playbackRate = state.speed;
    chrome.storage.sync.set({ speed: state.speed });
    updatePlayerUI();
  }

  function startReadingText(rawText, anchorEl = null) {
    const chunks = splitIntoChunks(rawText, anchorEl);
    if (!chunks.length) return;
    state.cache.clear();
    state.chunks = chunks;
    playIndex(0);
  }

  function startReadingPage() {
    const chunks = extractPageChunks();
    if (!chunks.length) return;
    state.cache.clear();
    state.chunks = chunks;
    playIndex(0);
  }

  function ensurePlayer() {
    if (playerEl) return;
    playerEl = document.createElement("div");
    playerEl.id = "mnfz-ext-player";
    playerEl.setAttribute("role", "region");
    playerEl.setAttribute("aria-label", "Mnfz Webpage Reader");
    playerEl.innerHTML = `
      <span class="mnfz-ext-drag" title="Drag to move">⠿</span>
      <button type="button" class="mnfz-ext-btn" id="mnfzExtPrev" title="Previous" aria-label="Previous paragraph">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6l8.5 6V6z"/></svg>
      </button>
      <button type="button" class="mnfz-ext-btn play" id="mnfzExtPlay" title="Play / Pause" aria-label="Play or Pause">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>
      </button>
      <button type="button" class="mnfz-ext-btn" id="mnfzExtNext" title="Next" aria-label="Next paragraph">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg>
      </button>
      <button type="button" class="mnfz-ext-speed" id="mnfzExtSpeed" title="Reading speed">1×</button>
      <div class="mnfz-ext-meta">
        <span class="mnfz-ext-count" id="mnfzExtCount">1 / 1</span>
        <span class="mnfz-ext-status" id="mnfzExtStatus">Mnfz</span>
      </div>
      <button type="button" class="mnfz-ext-btn" id="mnfzExtClose" title="Close Mnfz player" aria-label="Close">✕</button>
    `;
    document.body.appendChild(playerEl);

    playerEl.querySelector("#mnfzExtPrev").addEventListener("click", () => playIndex(state.index - 1));
    playerEl.querySelector("#mnfzExtPlay").addEventListener("click", togglePlayPause);
    playerEl.querySelector("#mnfzExtNext").addEventListener("click", () => playIndex(state.index + 1));
    playerEl.querySelector("#mnfzExtSpeed").addEventListener("click", cycleSpeed);
    playerEl.querySelector("#mnfzExtClose").addEventListener("click", () => stopPlayback(true));

    // Draggable handle so the reader can park the pill anywhere on any webpage
    const dragHandle = playerEl.querySelector(".mnfz-ext-drag");
    let drag = null;
    dragHandle.addEventListener("pointerdown", e => {
      e.preventDefault();
      const r = playerEl.getBoundingClientRect();
      drag = { dx: e.clientX - r.left, dy: e.clientY - r.top };
      playerEl.classList.add("dragging");
      playerEl.style.left = r.left + "px";
      playerEl.style.top = r.top + "px";
      playerEl.style.bottom = "auto";
      playerEl.style.transform = "none";
    });
    window.addEventListener("pointermove", e => {
      if (!drag) return;
      const maxL = Math.max(8, window.innerWidth - playerEl.offsetWidth - 8);
      const maxT = Math.max(8, window.innerHeight - playerEl.offsetHeight - 8);
      playerEl.style.left = Math.max(8, Math.min(maxL, e.clientX - drag.dx)) + "px";
      playerEl.style.top = Math.max(8, Math.min(maxT, e.clientY - drag.dy)) + "px";
    });
    window.addEventListener("pointerup", () => {
      if (!drag) return;
      drag = null;
      playerEl.classList.remove("dragging");
    });
  }

  function updatePlayerUI(statusText) {
    if (!playerEl) return;
    const playBtn = playerEl.querySelector("#mnfzExtPlay");
    const speedBtn = playerEl.querySelector("#mnfzExtSpeed");
    const countEl = playerEl.querySelector("#mnfzExtCount");
    const statusEl = playerEl.querySelector("#mnfzExtStatus");
    if (playBtn) {
      playBtn.innerHTML = state.playing
        ? '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>'
        : '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';
    }
    if (speedBtn) speedBtn.textContent = `${state.speed}×`;
    if (countEl) countEl.textContent = `${Math.min(state.index + 1, Math.max(1, state.chunks.length))} / ${Math.max(1, state.chunks.length)}`;
    if (statusEl && statusText) statusEl.textContent = statusText;
  }

  // Subtle floating "Read with Mnfz" pill when highlighting text on any website
  function ensureSelectionPill() {
    if (selPillEl) return;
    selPillEl = document.createElement("button");
    selPillEl.id = "mnfz-ext-sel-pill";
    selPillEl.type = "button";
    selPillEl.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg><span>Read with Mnfz</span>`;
    selPillEl.addEventListener("mousedown", e => {
      e.preventDefault();
      e.stopPropagation();
    });
    selPillEl.addEventListener("click", e => {
      e.preventDefault();
      e.stopPropagation();
      const txt = lastSelectedText;
      selPillEl.style.display = "none";
      if (txt) startReadingText(txt);
    });
    document.body.appendChild(selPillEl);
  }

  document.addEventListener("mouseup", () => {
    if (!state.showSelectionPill) return;
    setTimeout(() => {
      const sel = window.getSelection();
      const txt = sel ? sel.toString().trim() : "";
      if (txt.length < 4 || !sel.rangeCount) {
        if (selPillEl) selPillEl.style.display = "none";
        return;
      }
      // Do not show inside text inputs or Mnfz's own player
      const activeTag = document.activeElement && document.activeElement.tagName;
      if (activeTag === "INPUT" || activeTag === "TEXTAREA") return;
      const rect = sel.getRangeAt(0).getBoundingClientRect();
      if (!rect || (!rect.width && !rect.height)) return;
      lastSelectedText = txt;
      ensureSelectionPill();
      const left = Math.max(10, Math.min(window.innerWidth - 150, rect.left + rect.width / 2 - 64));
      const top = rect.top > 48 ? rect.top - 38 : Math.min(window.innerHeight - 44, rect.bottom + 8);
      selPillEl.style.left = left + "px";
      selPillEl.style.top = top + "px";
      selPillEl.style.display = "inline-flex";
    }, 20);
  });

  document.addEventListener("mousedown", e => {
    if (selPillEl && e.target !== selPillEl && !selPillEl.contains(e.target)) {
      selPillEl.style.display = "none";
    }
  });

  // Listen to popup & context menu commands
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg || !msg.type) return false;
    if (msg.type === "MNFZ_PING") {
      sendResponse({ ok: true });
      return true;
    }
    if (msg.type === "MNFZ_READ_PAGE") {
      startReadingPage();
      sendResponse({ ok: true, count: state.chunks.length });
      return true;
    }
    if (msg.type === "MNFZ_READ_SELECTION") {
      const selTxt = (msg.text || (window.getSelection() ? window.getSelection().toString() : "")).trim();
      if (!selTxt) {
        sendResponse({ ok: false, error: "Select some text on the page first." });
        return true;
      }
      startReadingText(selTxt);
      sendResponse({ ok: true, count: state.chunks.length });
      return true;
    }
    if (msg.type === "MNFZ_STOP") {
      stopPlayback(true);
      sendResponse({ ok: true });
      return true;
    }
    return false;
  });
})();
