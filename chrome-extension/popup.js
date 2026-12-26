const speedRange = document.getElementById("speedRange");
const speedVal = document.getElementById("speedVal");
const enVoiceSel = document.getElementById("enVoiceSel");
const arVoiceSel = document.getElementById("arVoiceSel");
const serverSel = document.getElementById("serverSel");
const selPillChk = document.getElementById("selPillChk");
const statusMsg = document.getElementById("statusMsg");

function setStatus(msg, isErr = false) {
  statusMsg.textContent = msg;
  statusMsg.classList.toggle("err", !!isErr);
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab || null;
}

async function sendToActiveTab(payload) {
  const tab = await getActiveTab();
  if (!tab || !tab.id || !/^https?:\/\//.test(tab.url || "")) {
    setStatus("Open a regular website (http/https) first.", true);
    return;
  }
  try {
    await chrome.tabs.sendMessage(tab.id, { type: "MNFZ_PING" });
  } catch (_) {
    await chrome.scripting.insertCSS({ target: { tabId: tab.id }, files: ["content.css"] });
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
  }
  chrome.tabs.sendMessage(tab.id, payload, res => {
    if (chrome.runtime.lastError) {
      setStatus("Could not connect to this tab. Reload the page and try again.", true);
      return;
    }
    if (res && res.ok) {
      if (payload.type === "MNFZ_STOP") setStatus("Playback stopped.");
      else window.close();
    } else {
      setStatus((res && res.error) || "Nothing readable found.", true);
    }
  });
}

function populateVoices(voices, savedEn, savedAr) {
  const enList = [];
  const arList = [];
  for (const v of voices) {
    const name = v.name || "";
    const eng = v.engine || "piper";
    const lbl = v.label || name;
    const isAr = eng === "tinyvoca" || /^ar[_-]/i.test(name) || /arabic|tinyvoca|kareem|العربية|[\u0600-\u06FF]/i.test(lbl + " " + name);
    const val = `${eng}|${name}`;
    if (isAr) arList.push({ val, lbl });
    else enList.push({ val, lbl });
  }
  if (enList.length) {
    enVoiceSel.innerHTML = enList.map(x => `<option value="${x.val}">${x.lbl}</option>`).join("");
    if (enList.some(x => x.val === savedEn)) enVoiceSel.value = savedEn;
  }
  if (arList.length) {
    arVoiceSel.innerHTML = arList.map(x => `<option value="${x.val}">${x.lbl}</option>`).join("");
    if (arList.some(x => x.val === savedAr)) arVoiceSel.value = savedAr;
  }
}

function loadServerVoices(serverBase, savedEn, savedAr) {
  setStatus("Connecting to Mnfz…");
  chrome.runtime.sendMessage({ type: "MNFZ_FETCH_VOICES", serverBase }, res => {
    if (res && res.ok) {
      populateVoices(res.voices || [], savedEn, savedAr);
      setStatus(`Connected · ${(res.voices || []).length} voices ready`);
    } else {
      setStatus(
        serverBase.includes("127.0.0.1")
          ? "Local Mnfz Desktop isn't running on port 8001."
          : "Using default voices (offline or unreachable).",
        true
      );
    }
  });
}

chrome.runtime.sendMessage({ type: "MNFZ_GET_SETTINGS" }, res => {
  const s = (res && res.settings) || {};
  const spd = Number(s.speed) || 1.0;
  speedRange.value = String(spd);
  speedVal.textContent = `${spd}×`;
  serverSel.value = s.serverBase || "https://mnfz.tech";
  selPillChk.checked = s.showSelectionPill !== false;
  const savedEn = `${s.enEngine || "piper"}|${s.enVoice || "en_US-lessac-medium"}`;
  const savedAr = `${s.arEngine || "piper"}|${s.arVoice || "ar_JO-kareem-medium"}`;
  loadServerVoices(serverSel.value, savedEn, savedAr);
});

speedRange.addEventListener("input", () => {
  const spd = Number(speedRange.value) || 1.0;
  speedVal.textContent = `${spd}×`;
  chrome.storage.sync.set({ speed: spd });
});

enVoiceSel.addEventListener("change", () => {
  const [enEngine, enVoice] = enVoiceSel.value.split("|");
  chrome.storage.sync.set({ enEngine, enVoice });
});

arVoiceSel.addEventListener("change", () => {
  const [arEngine, arVoice] = arVoiceSel.value.split("|");
  chrome.storage.sync.set({ arEngine, arVoice });
});

serverSel.addEventListener("change", () => {
  const serverBase = serverSel.value;
  chrome.storage.sync.set({ serverBase });
  loadServerVoices(serverBase, enVoiceSel.value, arVoiceSel.value);
});

selPillChk.addEventListener("change", () => {
  chrome.storage.sync.set({ showSelectionPill: selPillChk.checked });
});

document.getElementById("readPageBtn").addEventListener("click", () => {
  sendToActiveTab({ type: "MNFZ_READ_PAGE" });
});
document.getElementById("readSelBtn").addEventListener("click", () => {
  sendToActiveTab({ type: "MNFZ_READ_SELECTION" });
});
document.getElementById("stopBtn").addEventListener("click", () => {
  sendToActiveTab({ type: "MNFZ_STOP" });
});
