/* Mnfz sync: an outbox of real changes, visible save states, retries, queued deletions and drawings.
 * "Saved to your account" appears only after the server has acknowledged the write. */
(function () {
'use strict';
const STR = {
    en: { saving: 'Saving…', account: 'Saved to your Mnfz account', device: 'Saved on this device',
        retry: 'Saved on this device. Will try your account again.', conflict: 'This note also changed elsewhere. Both versions are kept.',
        signin: 'Sign in again to save to your account.', full: 'Library full. Open now on this device only. Remove a book to save it.',
        unsaved: 'Open on this device. Not saved to your account yet.', failed: 'Not saved. Try again.' },
    ar: { saving: 'جارٍ الحفظ…', account: 'حُفظ في حسابك على منفذ', device: 'محفوظ على هذا الجهاز',
        retry: 'محفوظ على هذا الجهاز. سنحاول الحفظ في حسابك مرة أخرى.', conflict: 'تغيّرت هذه الملاحظة في مكان آخر أيضًا. أبقينا النسختين.',
        signin: 'سجّل الدخول من جديد للحفظ في حسابك.', full: 'المكتبة ممتلئة. الملف مفتوح على هذا الجهاز فقط. احذف كتابًا لحفظه.',
        unsaved: 'الملف مفتوح على هذا الجهاز ولم يُحفظ في حسابك بعد.', failed: 'لم يتم الحفظ. حاول مرة أخرى.' },
};
const t = (k) => STR[document.documentElement.lang === 'ar' ? 'ar' : 'en'][k];
const BACKOFF = [2000, 5000, 15000, 30000, 60000];
const DELETES = () => 'mnfz-note-deletes:' + currentLibraryOwner();
const rawFetch = window.fetch.bind(window);

const chip = document.createElement('div');
chip.id = 'saveState';
chip.setAttribute('role', 'status');
chip.hidden = true;
document.body.append(chip);
let hideTimer;
let drawingPending = false;          // drawn or erased here and not yet acknowledged
function state(key) {
    if (drawingPending && (key === 'account' || key === 'device')) key = 'saving';
    clearTimeout(hideTimer);
    chip.hidden = false;
    chip.dataset.state = key;
    chip.textContent = t(key);
    if (key === 'account' || key === 'device' || key === 'conflict') hideTimer = setTimeout(() => { chip.hidden = true; }, 4000);
}

const read = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) || fallback; } catch (_) { return fallback; } };
const write = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) {} };
const sig = (n) => JSON.stringify([Number(n.page || 1), Number.isInteger(n.startIdx) ? n.startIdx : null,
    Number.isInteger(n.endIdx) ? n.endIdx : null, n.text || '', n.tag || '', n.layerId || 'highlights']);
const channel = 'BroadcastChannel' in window ? new BroadcastChannel('mnfz-sync') : null;

let running = false, again = false, attempt = 0, retryTimer;
function retryLater() {
    state('retry');
    clearTimeout(retryTimer);
    retryTimer = setTimeout(flush, BACKOFF[Math.min(attempt++, BACKOFF.length - 1)]);
}

async function post(url, body) {
    const res = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: _workspaceHeaders(), body: JSON.stringify(body) });
    if (res.status === 401 || res.status === 403) throw Object.assign(new Error('auth'), { auth: true });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
}

/* Mnjm reviews, rule changes, removals and chapter lists can be replayed safely, so they wait here while offline. */
const EDITS = () => 'mnfz-edits:' + currentLibraryOwner();
async function flushEdits() {
    let sent = 0;
    for (const edit of read(EDITS(), [])) {
        const res = await rawFetch(edit.url, { method: edit.method, credentials: 'same-origin', headers: _workspaceHeaders(), body: edit.body });
        if (res.status === 401 || res.status === 403) throw Object.assign(new Error('auth'), { auth: true });
        if (res.status >= 500 || res.status === 429) throw new Error('HTTP ' + res.status);
        write(EDITS(), read(EDITS(), []).filter((x) => x.at !== edit.at));      // done, or refused for good
        if (res.ok || res.status === 404) sent++;
    }
    return sent;
}
function keepEdit(url, method, body) {
    const others = read(EDITS(), []).filter((x) => !(x.url === url && x.method === method));
    write(EDITS(), [...others, { url, method, body, at: Date.now() + Math.random() }].slice(-200));
    retryLater();
    return new Response('{"ok":true,"queued":true}', { status: 202, headers: { 'Content-Type': 'application/json' } });
}

/* A deletion made offline is remembered until the server confirms it, so the note cannot come back. */
async function flushDeletes() {
    for (const id of read(DELETES(), [])) {
        const res = await fetch(`/api/notes/${encodeURIComponent(id)}`, { method: 'DELETE', credentials: 'same-origin', headers: _workspaceHeaders() });
        if (!res.ok) throw new Error('HTTP ' + res.status);
        write(DELETES(), read(DELETES(), []).filter((x) => x !== id));
    }
}

async function syncNotes() {
    const doc = serverPdfDocId || currentDocId;
    if (!doc || !Array.isArray(stickyNotes)) return { wrote: false };
    const owner = currentLibraryOwner(), ackKey = stickyStorageKey() + ':ack';
    let ack = read(ackKey, {});
    const dirty = stickyNotes.filter((n) => n.origin !== 'assistant' && (!ack[n.id] || ack[n.id].sig !== sig(n))).slice(0, 50);
    const sent = new Map(dirty.map((n) => [n.id, sig(n)]));
    if (dirty.length) state('saving');
    const data = await post('/api/notes/sync', { doc_id: doc, space_id: _activeSpaceId || '', notes: dirty.map((n) => ({
        id: n.id, doc_id: doc, space_id: n.space_id || _activeSpaceId || '', page: Number(n.page || 1), chapter_hint: n.chapter_hint || '',
        startIdx: Number.isInteger(n.startIdx) ? n.startIdx : null, endIdx: Number.isInteger(n.endIdx) ? n.endIdx : null,
        quote: n.quote || '', text: n.text || '', tag: n.tag || '', layerId: n.layerId || 'highlights', source: n.source || 'user',
        ts: n.ts || Date.now(), rev: ack[n.id] ? ack[n.id].rev : null, dirty: true })) });
    // Another book or account was opened while waiting: drop the reply.
    if (owner !== currentLibraryOwner() || doc !== (serverPdfDocId || currentDocId)) return { wrote: false };

    const local = new Map(stickyNotes.map((n) => [n.id, n]));
    const deleting = new Set(read(DELETES(), []));
    const next = [], nextAck = {};
    for (const server of data.notes || []) {
        if (deleting.has(server.id)) continue;
        const mine = local.get(server.id);
        const conflicted = (data.conflicts || []).some((c) => c.id === server.id);
        const editedInFlight = mine && !conflicted && sent.has(server.id) && sig(mine) !== sent.get(server.id);
        const editedUnsent = mine && !sent.has(server.id) && ack[server.id] && ack[server.id].sig !== sig(mine);
        next.push(editedInFlight || editedUnsent ? { ...server, ...mine, rev: server.rev } : server);
        nextAck[server.id] = { sig: sig(server), rev: server.rev };
        local.delete(server.id);
    }
    // Left over: never acknowledged means still unsent; acknowledged means deleted or dismissed elsewhere.
    for (const note of local.values()) if (!ack[note.id] && note.origin !== 'assistant') next.push(note);
    const changed = JSON.stringify(next.map((n) => [n.id, sig(n), n.review, n.anchor_state]).sort())
        !== JSON.stringify(stickyNotes.map((n) => [n.id, sig(n), n.review, n.anchor_state]).sort());
    stickyNotes = next.sort((a, b) => (b.ts || 0) - (a.ts || 0));
    write(ackKey, nextAck);
    write(stickyStorageKey(), stickyNotes);
    if (changed) {
        updatePenBadge();
        for (let p = 1; p <= pdfPages.length; p++) paintStickyHighlightsOnPage(p);
        renderStickyNotesRail();
    }
    if ((data.conflicts || []).length) state('conflict');
    const remaining = stickyNotes.some((n) => n.origin !== 'assistant' && (!nextAck[n.id] || nextAck[n.id].sig !== sig(n)));
    return { wrote: dirty.length > 0, more: remaining && dirty.length === 50, conflict: (data.conflicts || []).length > 0 };
}

let inkPulled = '';         // book whose drawings were fetched since it was last refreshed
async function syncInk() {
    // A book reopened from the account is already identified by its content hash.
    const doc = serverPdfDocId || (/^[0-9a-f]{64}$/.test(currentDocId || '') ? currentDocId : '');
    if (!doc) return false;
    const owner = currentLibraryOwner(), key = _inkStorageKey() + ':ack';
    const ack = read(key, []), have = new Set(_inkState.strokes.map((s) => s.id));
    const add = _inkState.strokes.filter((s) => !ack.includes(s.id)).slice(0, 200);
    const remove = ack.filter((id) => !have.has(id));
    if (!add.length && !remove.length) drawingPending = false;      // erased again before it was sent
    // Nothing drawn or erased here and already fetched: no request.
    if (!add.length && !remove.length && inkPulled === owner + ':' + doc) return false;
    const data = await post('/api/ink/sync', { doc_id: doc, add, remove });
    if (owner !== currentLibraryOwner() || doc !== (serverPdfDocId || currentDocId)) return false;
    inkPulled = owner + ':' + doc;
    const server = new Map(data.strokes.map((s) => [s.id, s]));
    const added = new Set(add.map((s) => s.id));
    // Keep what was drawn while waiting; keep erased what was erased while waiting.
    const erasedNow = new Set([...have].filter((id) => !_inkState.strokes.some((s) => s.id === id)));
    const fresh = _inkState.strokes.filter((s) => !server.has(s.id) && !ack.includes(s.id) && !added.has(s.id));
    const before = _inkState.strokes.map((s) => s.id).sort().join();
    _inkState.strokes = [...data.strokes.filter((s) => !erasedNow.has(s.id)), ...fresh];
    write(key, data.strokes.map((s) => s.id));
    write(_inkStorageKey(), _inkState.strokes);
    drawingPending = fresh.length > 0;
    if (before !== _inkState.strokes.map((s) => s.id).sort().join()) renderAllInkPages();
    return add.length > 0 || remove.length > 0;
}

async function flush() {
    if (running) { again = true; return; }
    if (!currentDocId && !read(EDITS(), []).length) return;
    running = true;
    clearTimeout(retryTimer);
    try {
        const edits = await flushEdits();
        if (edits && !currentDocId) state(isSignedIn() ? 'account' : 'device');
        if (!currentDocId) return;
        await flushDeletes();
        const notes = await syncNotes();
        const ink = await syncInk();
        attempt = 0;
        if (notes.wrote || ink || edits) {
            if (!notes.conflict) state(isSignedIn() ? 'account' : 'device');
            channel?.postMessage({ doc: serverPdfDocId || currentDocId });
        } else if (chip.dataset.state === 'retry' || (chip.dataset.state === 'saving' && !drawingPending)) chip.hidden = true;
        if (notes.more || (ink && drawingPending)) again = true;      // more than one batch, or drawn meanwhile
    } catch (error) {
        if (error.auth) state('signin');
        else retryLater();
    } finally {
        running = false;
        if (again) { again = false; flush(); }
    }
}
let debounce;
const soon = (ms = 420) => { clearTimeout(debounce); debounce = setTimeout(flush, ms); };

window.syncStickyNotesToServer = async function () { await flush(); };
window.deleteServerStickyNote = async function (id) {
    if (!id) return;
    write(DELETES(), [...new Set([...read(DELETES(), []), id])].slice(-500));
    await flush();
};
const baseSaveInk = window.saveDocInkStrokes;
window.saveDocInkStrokes = function () { baseSaveInk(); drawingPending = true; state('saving'); soon(900); };

/* Refresh on return and reconnect. No timers while idle. */
let lastPull = 0;
function pull() {
    if (document.hidden || !document.body.classList.contains('reader-active') || Date.now() - lastPull < 5000) return;
    lastPull = Date.now();
    inkPulled = '';
    flush();
}
window.addEventListener('online', () => { attempt = 0; inkPulled = ''; flush(); });
setTimeout(() => { if (read(EDITS(), []).length) flush(); }, 1500);      // left over from an earlier visit
window.addEventListener('focus', pull);
document.addEventListener('visibilitychange', pull);
if (channel) channel.onmessage = (e) => { if (e.data && e.data.doc === (serverPdfDocId || currentDocId)) soon(50); };
window.addEventListener('mnfz:account', () => { clearTimeout(retryTimer); clearTimeout(debounce); attempt = 0; drawingPending = false; chip.hidden = true; });

/* Mnjm and chapter edits report the same states as notes. Replayable ones are queued; new items are not,
 * because their form keeps the text for another try. */
window.fetch = async function (input, init) {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const method = ((init && init.method) || 'GET').toUpperCase();
    const watched = method !== 'GET' && /^\/(api\/kg\/|user\/mnjm\/|api\/docs\/[^/]+\/chapters)/.test(url)
        && !String((init && init.body) || '').includes('"mode":"preview"');
    if (!watched) return rawFetch(input, init);
    const replayable = /^\/(api\/kg\/(entities|edges)\/[^/?]+|api\/kg\/ontology|user\/mnjm\/.+\/review|api\/docs\/[^/]+\/chapters)(\?|$)/.test(url);
    const quiet = url.includes('/chapters');          // sent automatically on opening: only speak up if it fails
    if (!quiet) state('saving');
    try {
        const res = await rawFetch(input, init);
        if (replayable && res.status >= 500) return keepEdit(url, method, init.body);
        if (!res.ok) state('failed');
        else if (!quiet) state(isSignedIn() ? 'account' : 'device');
        return res;
    } catch (error) {
        if (replayable) return keepEdit(url, method, init.body);
        state('failed');
        throw error;
    }
};

/* "Follow assistant": one window checks for changes every 3 seconds for at most 60 seconds. Off unless enabled. */
let following = null;
function stopFollow() {
    clearInterval(following);
    following = null;
    try { localStorage.removeItem('mnfz-follow-until'); } catch (_) {}
}
async function follow() {
    if (!isSignedIn() || following || Number(localStorage.getItem('mnfz-follow-until') || 0) > Date.now()) return false;
    const until = Date.now() + 60000;
    localStorage.setItem('mnfz-follow-until', String(until));
    const owner = currentLibraryOwner();
    const read = async (after) => (await rawFetch('/user/changes?after=' + after, { credentials: 'same-origin' })).json();
    let cursor = 0, page = await read(0);
    for (let i = 0; page.more && i < 10; i++) page = await read(page.cursor);
    cursor = page.cursor || 0;
    following = setInterval(async () => {
        if (Date.now() > until || document.hidden || !navigator.onLine || owner !== currentLibraryOwner()) return stopFollow();
        try {
            const next = await read(cursor);
            if (next.changes && next.changes.length) { cursor = next.cursor; inkPulled = ''; flush(); }
        } catch (_) { stopFollow(); }
    }, 3000);
    return true;
}
window.addEventListener('mnfz:account', stopFollow);

window.MnfzSync = { follow, stopFollow, following: () => !!following, flush, state, saved: (value) => { if (value === 'library-full') state('full'); else if (value === 'failed') state('unsaved'); } };
}());
