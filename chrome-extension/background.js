/* Mnfz Chrome Extension — Manifest V3 Background Service Worker
 * Proxies /synthesize and /voices calls to Mnfz Cloud (https://mnfz.app) or
 * Local Mnfz Desktop (http://127.0.0.1:8001) so strict page CSP/CORS never blocks audio.
 */

const DEFAULT_SETTINGS = {
  serverBase: "https://mnfz.app",
  enVoice: "en_US-lessac-medium",
  enEngine: "piper",
  arVoice: "ar_JO-kareem-medium",
  arEngine: "piper",
  speed: 1.0,
  showSelectionPill: true,
};

function sanitizeBaseUrl(url) {
  const clean = String(url || DEFAULT_SETTINGS.serverBase).trim().replace(/\/+$/, "");
  // A saved mnfz.tech (the former address) falls through to the default below.
  if (
    clean === "https://mnfz.app" ||
    /^http:\/\/(127\.0\.0\.1|localhost)(:\d{2,5})?$/.test(clean)
  ) {
    return clean;
  }
  return DEFAULT_SETTINGS.serverBase;
}

async function getSettings() {
  const stored = await chrome.storage.sync.get(DEFAULT_SETTINGS);
  return { ...DEFAULT_SETTINGS, ...stored, serverBase: sanitizeBaseUrl(stored.serverBase) };
}

function arrayBufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  const chunkSize = 0x8000;
  let binary = "";
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

// Register right-click context menu items on install/update
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "mnfz-read-selection",
      title: "Read selection with Mnfz",
      contexts: ["selection"],
    });
    chrome.contextMenus.create({
      id: "mnfz-read-page",
      title: "Read this page with Mnfz",
      contexts: ["page"],
    });
  });
});

async function ensureContentScript(tabId) {
  try {
    await chrome.tabs.sendMessage(tabId, { type: "MNFZ_PING" });
  } catch (_) {
    await chrome.scripting.insertCSS({ target: { tabId }, files: ["content.css"] });
    await chrome.scripting.executeScript({ target: { tabId }, files: ["content.js"] });
  }
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (!tab || !tab.id) return;
  try {
    await ensureContentScript(tab.id);
    if (info.menuItemId === "mnfz-read-selection") {
      await chrome.tabs.sendMessage(tab.id, {
        type: "MNFZ_READ_SELECTION",
        text: info.selectionText || "",
      });
    } else if (info.menuItemId === "mnfz-read-page") {
      await chrome.tabs.sendMessage(tab.id, { type: "MNFZ_READ_PAGE" });
    }
  } catch (err) {
    console.warn("[Mnfz Extension] Context menu action failed:", err);
  }
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || !msg.type) return false;

  if (msg.type === "MNFZ_GET_SETTINGS") {
    getSettings().then(settings => sendResponse({ ok: true, settings }));
    return true;
  }

  if (msg.type === "MNFZ_FETCH_VOICES") {
    (async () => {
      try {
        const s = await getSettings();
        const base = sanitizeBaseUrl(msg.serverBase || s.serverBase);
        const res = await fetch(`${base}/voices`, { method: "GET" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        sendResponse({ ok: true, voices: Array.isArray(data) ? data : (data.voices || []), serverBase: base });
      } catch (err) {
        sendResponse({ ok: false, error: err.message || "Could not reach Mnfz server." });
      }
    })();
    return true;
  }

  if (msg.type === "MNFZ_SYNTHESIZE") {
    (async () => {
      try {
        const s = await getSettings();
        const base = sanitizeBaseUrl(msg.serverBase || s.serverBase);
        const text = String(msg.text || "").trim();
        if (!text) throw new Error("Empty text");
        const isAr = /[\u0600-\u06FF]/.test(text);
        const voice = msg.voice || (isAr ? s.arVoice : s.enVoice);
        const engine = msg.engine || (isAr ? s.arEngine : s.enEngine);

        const res = await fetch(`${base}/synthesize`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, voice, engine }),
        });
        if (!res.ok) {
          let errMsg = `Synthesis failed (HTTP ${res.status})`;
          try {
            const j = await res.json();
            if (j && j.error) errMsg = j.error;
          } catch (_) {}
          throw new Error(errMsg);
        }
        const buf = await res.arrayBuffer();
        const b64 = arrayBufferToBase64(buf);
        sendResponse({ ok: true, audioDataUrl: `data:audio/wav;base64,${b64}` });
      } catch (err) {
        sendResponse({ ok: false, error: err.message || "Could not synthesize audio." });
      }
    })();
    return true;
  }

  return false;
});
