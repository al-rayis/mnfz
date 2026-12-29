/* Mnfz shell: session, navigation, Home composer, recent picker, startup order.
 * Loaded after the main script; it reuses that script's view functions. */
(function () {
'use strict';

const STR = {
    en: {
        menu: 'Menu', close: 'Close', home: 'Home', library: 'Library', mnjm: 'Mnjm', studio: 'Voice Studio',
        voices: 'Saved voices', connect: 'Connect an Assistant', whatsapp: 'WhatsApp', together: 'Read together', desktop: 'Desktop app',
        stats: 'Reading stats', settings: 'Settings', help: 'Help and privacy', expand: 'Keep menu open',
        heading: 'What are you reading?', ask: 'Ask Mnfz about a book…', agent: 'Mnfz Agent',
        upload: 'Upload PDF', recent: 'Recent', sample: 'Try a sample', send: 'Send', mic: 'Dictate a question',
        fresh: 'New conversation', recentTitle: 'Recent books', sampleTitle: 'Try a sample',
        browse: 'Browse library', en: 'English sample', ar: 'Arabic sample', page: 'Page {p} of {t}',
        pageOnly: 'Page {p}', remove: 'Remove book', attached: 'Attached book', open: 'Open',
        which: 'Which book? Choose one with Recent, or upload a PDF.',
        howUpload: 'Press “Upload PDF”, or drop a PDF anywhere on this page. Then tap a sentence to listen, highlight, add a note or ask.',
        howNote: 'Open the book, tap a sentence and choose Note. For exact words, press and hold, or use Go to, then Highlight words.',
        howListen: 'Open a book, tap a sentence and choose Listen, or press Play. Speed and voice are in the player.',
        howConnect: 'Open the menu and choose “Connect an Assistant”. You approve which books it may read.',
        added: '“{n}” is ready. Your question is still here.', back: 'Return to the book', pause: 'Pause',
        play: 'Play', signIn: 'Sign in', ended: 'Your session ended. Sign in again to keep working.',
        failedSave: 'Open on this device. Try saving again.', retry: 'Try saving again',
        lastOpened: 'Opened {d}', reader: 'Reader navigation', lang: 'العربية',
    },
    ar: {
        menu: 'القائمة', close: 'إغلاق', home: 'الرئيسية', library: 'المكتبة', mnjm: 'منجم', studio: 'استوديو الصوت',
        voices: 'الأصوات المحفوظة', connect: 'ربط مساعد', whatsapp: 'واتساب', together: 'القراءة معًا', desktop: 'تطبيق الكمبيوتر',
        stats: 'إحصاءات القراءة', settings: 'الإعدادات', help: 'المساعدة والخصوصية', expand: 'إبقاء القائمة مفتوحة',
        heading: 'ماذا تقرأ اليوم؟', ask: 'اسأل منفذ عن كتاب…', agent: 'وكيل منفذ',
        upload: 'رفع PDF', recent: 'الأخيرة', sample: 'جرّب مثالًا', send: 'إرسال', mic: 'أملِ سؤالًا',
        fresh: 'محادثة جديدة', recentTitle: 'الكتب الأخيرة', sampleTitle: 'جرّب مثالًا',
        browse: 'تصفح المكتبة', en: 'مثال إنجليزي', ar: 'مثال عربي', page: 'صفحة {p} من {t}',
        pageOnly: 'صفحة {p}', remove: 'إزالة الكتاب', attached: 'الكتاب المرفق', open: 'فتح',
        which: 'أي كتاب؟ اختر من «الأخيرة» أو ارفع ملف PDF.',
        howUpload: 'اضغط «رفع PDF» أو أفلت الملف في أي مكان في الصفحة، ثم المس جملة لتستمع أو تظلل أو تكتب ملاحظة أو تسأل.',
        howNote: 'افتح الكتاب والمس جملة ثم اختر «ملاحظة». لتحديد كلمات بعينها اضغط مطولًا، أو اختر «انتقال» ثم «تظليل كلمات».',
        howListen: 'افتح كتابًا والمس جملة واختر «استمع»، أو اضغط تشغيل. السرعة والصوت في المشغّل.',
        howConnect: 'افتح القائمة واختر «ربط مساعد». أنت توافق على الكتب التي يمكنه قراءتها.',
        added: '«{n}» جاهز، وسؤالك ما زال هنا.', back: 'العودة إلى الكتاب', pause: 'إيقاف مؤقت',
        play: 'تشغيل', signIn: 'تسجيل الدخول', ended: 'انتهت الجلسة. سجّل الدخول من جديد للمتابعة.',
        failedSave: 'الملف مفتوح على هذا الجهاز. حاول الحفظ مرة أخرى.', retry: 'إعادة محاولة الحفظ',
        lastOpened: 'فُتح {d}', reader: 'التنقل', lang: 'English',
    },
};

const ICONS = {
    together: 'M4 19v-1a4 4 0 014-4h2a4 4 0 014 4v1M9 11a3 3 0 100-6 3 3 0 000 6M15 5.3a3 3 0 010 5.4M17 14.3a4 4 0 013 3.7v1',
    menu: 'M4 7h16M4 12h16M4 17h16', home: 'M4 11l8-7 8 7M6 10v10h12V10', library: 'M5 4h4v16H5zM11 4h4v16h-4zM17 5l3 .8-3 14.5',
    mnjm: 'M6 6h.01M18 6h.01M12 18h.01M8 7l3 9M16 7l-3 9M9 6h6', studio: 'M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4',
    voices: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM6 11a6 6 0 0 0 12 0M12 17v4',
    connect: 'M9 7V3M15 7V3M7 7h10v4a5 5 0 0 1-10 0zM12 16v5', whatsapp: 'M4 20l1.4-4.2A8 8 0 1 1 8.4 18.7z',
    desktop: 'M3 5h18v11H3zM8 20h8M12 16v4', stats: 'M5 20v-7M12 20V5M19 20v-10',
    settings: 'M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4', help: 'M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18z',
    upload: 'M12 15V4M7 9l5-5 5 5M4 16v4h16v-4', recent: 'M12 7v5l3 2M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18z',
    send: 'M12 19V5M6 11l6-6 6 6', mic: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM6 11a6 6 0 0 0 12 0M12 17v4',
    close: 'M6 6l12 12M18 6L6 18', fresh: 'M12 5v14M5 12h14', pin: 'M9 4h6l-1 6 3 3H7l3-3zM12 13v7',
};

const $ = (id) => document.getElementById(id);
const lang = () => (document.documentElement.lang === 'ar' ? 'ar' : 'en');
const t = (key, vars) => (STR[lang()][key] || STR.en[key] || key)
    .replace(/\{(\w)\}/g, (_, name) => (vars && vars[name] !== undefined ? vars[name] : ''));
const icon = (name) => `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`;
const narrow = () => window.matchMedia('(max-width: 720px)').matches;
const wide = () => window.matchMedia('(min-width: 1100px)').matches;

function paint(root = document) {
    root.querySelectorAll('[data-icon]').forEach((el) => {
        if (!el.querySelector(':scope > svg')) el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon));
    });
    root.querySelectorAll('[data-t]').forEach((el) => { el.textContent = t(el.dataset.t); });
    root.querySelectorAll('[data-t-label]').forEach((el) => {
        el.setAttribute('aria-label', t(el.dataset.tLabel));
        el.setAttribute('title', t(el.dataset.tLabel));
    });
    root.querySelectorAll('[data-t-ph]').forEach((el) => { el.placeholder = t(el.dataset.tPh); });
}

/* ── Layers over the page: drawer and sheets ─────────────────────────────── */
const stack = [];
function focusables(el) {
    return [...el.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select,textarea,[tabindex]:not([tabindex="-1"])')]
        .filter((x) => x.offsetParent !== null || x === document.activeElement);
}
let lastControl = null;
document.addEventListener('click', (e) => { const c = e.target.closest('button,a[href]'); if (c) lastControl = c; }, true);
function openLayer(el, onClose) {
    if (stack.some((s) => s.el === el)) return;
    const active = document.activeElement;
    const entry = { el, onClose, opener: active && active !== document.body ? active : lastControl };
    stack.push(entry);
    el.hidden = false;
    el.classList.add('open');
    el.setAttribute('aria-modal', 'true');
    $('shellScrim').hidden = false;
    history.pushState({ shell: stack.length }, '');
    requestAnimationFrame(() => { const first = focusables(el)[0]; if (first) first.focus(); });
}
function dropLayer() {
    const entry = stack.pop();
    if (!entry) return;
    entry.el.classList.remove('open');
    entry.el.removeAttribute('aria-modal');
    if (entry.el.dataset.sheet !== undefined) entry.el.hidden = true;
    $('shellScrim').hidden = stack.length === 0;
    if (entry.onClose) entry.onClose();
    if (entry.opener && entry.opener.focus) entry.opener.focus();
}
/* Close through history so the browser Back button and the close button behave alike. */
function closeLayer() { if (stack.length) history.back(); }
function closeAll() { while (stack.length) dropLayer(); }

document.addEventListener('keydown', (e) => {
    const top = stack[stack.length - 1];
    if (!top) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeLayer(); return; }
    if (e.key !== 'Tab') return;
    // Move focus ourselves: Safari does not Tab to buttons by default.
    const items = focusables(top.el);
    if (!items.length) return;
    e.preventDefault();
    const at = items.indexOf(document.activeElement);
    const next = at < 0 ? 0 : (at + (e.shiftKey ? -1 : 1) + items.length) % items.length;
    items[next].focus();
}, true);

let readerEntry = false;
window.addEventListener('popstate', () => {
    if (stack.length) { dropLayer(); return; }
    if (readerEntry && !isHome()) { readerEntry = false; showLibraryHome(); setLibraryFilter('agent'); }
});

/* ── Navigation ──────────────────────────────────────────────────────────── */
const appShell = () => $('appShell');
const isHome = () => appShell().classList.contains('library-mode');

function syncMode() {
    const home = isHome();
    document.body.classList.toggle('shell-home', home);
    document.body.classList.toggle('shell-agent', home && libraryFilter === 'agent');
    if (!home && !readerEntry) { readerEntry = true; history.pushState({ reader: true }, ''); }
    if (home) document.body.classList.remove('reader-active');
    updateReturnBar();
}

function goHome(filter) {
    closeAll();
    showLibraryHome();
    setLibraryFilter(filter);
    syncMode();
}

const ACTIONS = {
    home: () => goHome('agent'),
    library: () => goHome('all'),
    voices: () => goHome('voices'),
    mnjm: () => { closeAll(); openKgModal(); },
    connect: () => { closeAll(); openAgentGatewayModal(); },
    whatsapp: () => { closeAll(); openWhatsappConnectModal(); },
    stats: () => { closeAll(); openStatsModal(); },
    settings: () => { closeAll(); openAccessPanel(); },
    help: () => { closeAll(); openTrustModal('help'); },
};

$('menuTogether').hidden = isDesktop || window.MNFZ_FEATURES?.together === false;      // shared books live on the website

function toggleMenu() {
    const menu = $('spLeftRail');
    if (menu.classList.contains('open')) { closeLayer(); return; }
    if (wide()) {
        const expanded = !document.body.classList.contains('menu-expanded');
        document.body.classList.toggle('menu-expanded', expanded);
        try { localStorage.setItem('mnfz-menu-expanded', expanded ? '1' : ''); } catch (_) {}
        document.querySelectorAll('[data-menu-toggle]').forEach((b) => b.setAttribute('aria-expanded', String(expanded)));
        return;
    }
    openLayer(menu, () => document.querySelectorAll('[data-menu-toggle]').forEach((b) => b.setAttribute('aria-expanded', 'false')));
    document.querySelectorAll('[data-menu-toggle]').forEach((b) => b.setAttribute('aria-expanded', 'true'));
}
window.matchMedia('(min-width: 1100px)').addEventListener('change', closeAll);

/* ── Attached book, recent picker, conversation ──────────────────────────── */
const books = () => getAttachableSpaceDocs();
const attachedId = () => (_standaloneAgentCtx.startsWith('doc:') ? _standaloneAgentCtx.slice(4) : '');
const titleOf = (item) => String((item && (item.fileName || item.id)) || 'PDF').replace(/\.pdf$/i, '');

function attach(id) {
    _standaloneAgentCtx = id ? 'doc:' + id : '';
    renderHome();
    $('agentStandaloneInput').focus({ preventScroll: true });
}

function renderHome() {
    const chip = $('homeChip');
    const item = books().find((b) => b.id === attachedId());
    if (attachedId() && !item) _standaloneAgentCtx = '';
    chip.hidden = !item;
    if (item) chip.querySelector('.h2-chip-name').textContent = titleOf(item);
    const hasBooks = books().length > 0;
    const recent = $('homeRecentBtn');
    recent.querySelector('span').textContent = t(hasBooks ? 'recent' : 'sample');
    const talking = _standaloneAgentMsgs.length > 0;
    $('agentStandaloneView').classList.toggle('talking', talking);
    $('agentClearChatBtn').hidden = !talking;
    const feed = $('agentStandaloneFeed');
    feed.replaceChildren(..._standaloneAgentMsgs.map((m) => {
        const box = document.createElement('div');
        box.className = 'h2-msg ' + (m.role === 'user' ? 'user' : 'bot');
        box.dir = 'auto';
        const text = document.createElement('div');
        text.textContent = m.text;
        box.append(text);
        const go = m.link || (m.openDoc ? { docId: m.openDoc } : null);
        if (go) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'h2-btn';
            button.textContent = go.page ? `${t('open')} · ${t('pageOnly', { p: go.page })}` : t('open');
            button.addEventListener('click', () => openDocAtDeepLink(go.docId, go.page || progressOf(go.docId), go.noteId || ''));
            box.append(button);
        }
        return box;
    }));
    feed.scrollTop = feed.scrollHeight;
    window.MnfzReading?.home();
    updateSend();
}

const progressOf = (id) => Number((books().find((b) => b.id === id) || {}).progressPage || 1);

function renderRecent() {
    const list = $('agentRecentList');
    const items = books().slice().sort((a, b) => (b.lastOpenedAt || b.updatedAt || 0) - (a.lastOpenedAt || a.updatedAt || 0));
    $('recentHeading').textContent = t(items.length ? 'recentTitle' : 'sampleTitle');
    const row = (name, sub, run) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'h2-row';
        const a = document.createElement('span');
        a.className = 'h2-row-name';
        a.dir = 'auto';
        a.textContent = name;
        button.append(a);
        if (sub) {
            const b = document.createElement('span');
            b.className = 'h2-row-sub';
            b.textContent = sub;
            button.append(b);
        }
        button.addEventListener('click', run);
        return button;
    };
    if (!items.length) {
        list.replaceChildren(...['en', 'ar'].map((code) => row(t(code), '', () => { closeLayer(); loadSamplePdf(code); })));
        return;
    }
    list.replaceChildren(...items.slice(0, 5).map((item) => {
        const page = Number(item.progressPage || 1);
        const when = item.lastOpenedAt || item.updatedAt;
        const parts = [item.totalPages ? t('page', { p: page, t: item.totalPages }) : t('pageOnly', { p: page })];
        if (when) parts.push(t('lastOpened', { d: new Date(when).toLocaleDateString(lang() === 'ar' ? 'ar' : 'en-GB', { day: 'numeric', month: 'short' }) }));
        return row(titleOf(item), parts.join(' · '), () => { closeLayer(); setTimeout(() => attach(item.id), 0); });
    }));
}

function updateSend() {
    const input = $('agentStandaloneInput');
    $('agentStandaloneSendBtn').disabled = !input.value.trim() || busy;
}

function grow() {
    const input = $('agentStandaloneInput');
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 160) + 'px';
}

let busy = false;
const say = (role, text, extra) => { _standaloneAgentMsgs.push({ role, text, ...(extra || {}) }); renderHome(); };

/* Answers about using Mnfz come from here; reading questions need a chosen book. */
function localAnswer(q) {
    if (/(add|pin|save|write|create)\s+(a\s+)?note|(أضف|ثبّت|ثبت|سجّل|سجل|اكتب)\s+ملاحظة/i.test(q)) return 'howNote';
    const about = /how (do|can) i|how to|كيف (أ|يمكنني)/i.test(q);
    if (!about) return '';
    if (/upload|add.*(pdf|book)|رفع|أرفع/i.test(q)) return 'howUpload';
    if (/listen|voice|speed|audio|أستمع|الصوت|السرعة/i.test(q)) return 'howListen';
    if (/connect|assistant|أربط|مساعد/i.test(q)) return 'howConnect';
    if (/note|highlight|ملاحظة|تظليل/i.test(q)) return 'howNote';
    return '';
}

async function send(spoken) {
    const input = $('agentStandaloneInput');
    const question = (spoken || input.value || '').trim();
    if (!question || busy) return;
    const known = localAnswer(question);
    const docId = attachedId();
    if (known) {
        input.value = '';
        say('user', question);
        say('bot', t(known), known === 'howNote' && docId ? { openDoc: docId } : null);
        grow();
        return;
    }
    if (!docId) {               // never guess a book from recency; keep the draft
        say('bot', t('which'));
        openRecent();
        return;
    }
    busy = true;
    input.value = '';
    grow();
    say('user', question);
    try {
        const res = await fetch('/api/notes?doc_id=' + encodeURIComponent(docId), { headers: _workspaceHeaders() });
        const notes = res.ok ? ((await res.json()).notes || []) : [];
        const item = books().find((b) => b.id === docId);
        const reply = await fetch('/study-buddy/chat', {
            method: 'POST', credentials: 'same-origin', headers: _workspaceHeaders(),
            body: JSON.stringify({
                lang: lang(), history: _standaloneAgentMsgs.slice(-8).map((m) => ({ role: m.role === 'user' ? 'user' : 'assistant', content: m.text })),
                context: { doc_title: titleOf(item), notes: notes.slice(0, 12).map((n) => ({ page: n.page, quote: n.quote || '', text: n.text || '' })) },
            }),
        });
        const data = await reply.json();
        if (!reply.ok || !data.reply) throw new Error('no reply');
        say('bot', data.reply, { openDoc: docId });
    } catch (_) {
        input.value = question;  // keep the draft on a transient error
        say('bot', lang() === 'ar' ? 'تعذر الرد الآن. سؤالك محفوظ، حاول مرة أخرى.' : 'No reply just now. Your question is kept, try again.');
    } finally {
        busy = false;
        updateSend();
    }
}

function openRecent() {
    renderRecent();
    openLayer($('agentRecentCol'));
}

/* ── Return bar while audio plays ────────────────────────────────────────── */
function updateReturnBar() {
    const bar = $('returnBar');
    const audio = $('player');
    const active = isHome() && currentDocId && (isPlaying || bar.dataset.keep === '1');
    bar.hidden = !active;
    document.body.classList.toggle('has-return', !!active);
    if (!active) return;
    $('returnTitle').textContent = String(currentFileName || '').replace(/\.pdf$/i, '');
    $('returnToggle').textContent = t(audio.paused && !isPlaying ? 'play' : 'pause');
}

/* ── Account ─────────────────────────────────────────────────────────────── */
function clearPrivateState() {
    _standaloneAgentMsgs = [];
    _standaloneAgentCtx = '';
    $('agentStandaloneInput').value = '';
    renderHome();
}
window.addEventListener('mnfz:account', clearPrivateState);

async function startSession() {
    if (isDesktop) return;
    const legacy = localStorage.getItem('mnfz_token');
    const epoch = _sessionEpoch;
    try {
        const res = legacy
            ? await fetch('/auth/session/upgrade', { method: 'POST', headers: { Authorization: 'Bearer ' + legacy } })
            : await fetch('/auth/me', { credentials: 'same-origin' });
        const data = res.ok ? await res.json() : null;
        if (epoch !== _sessionEpoch) return;       // the reader signed in or out while this was on its way
        if (data) {
            adoptSession(data.user);
        } else if (res.status === 401) {
            const had = !!_authUser;
            adoptSession(null);
            if (had) setStatus(t('ended'), 'err');
        }
        localStorage.removeItem('mnfz_token');
    } catch (_) { /* offline: keep the local view until the server answers */ }
}

/* Order: sign-in, then a pending approval, then an explicit book or space link, then Home. */
async function startup() {
    const params = new URLSearchParams(location.search);
    const handle = params.get('return');
    if (handle && /^[\w-]{16,64}$/.test(handle)) {
        sessionStorage.setItem('mnfz_return', handle);
        if (params.get('switch')) await signOut();
        history.replaceState({}, '', location.pathname);
    }
    await startSession();
    const pending = sessionStorage.getItem('mnfz_return');
    if (pending) {
        if (isSignedIn()) {
            sessionStorage.removeItem('mnfz_return');
            location.assign('/approve?request=' + encodeURIComponent(pending));
            return;
        }
        openAuthModal();
    }
    await handleStartupDeepLink();
    syncMode();
    renderHome();
}

/* ── Wiring ──────────────────────────────────────────────────────────────── */
function init() {
    paint();
    if (wide() && localStorage.getItem('mnfz-menu-expanded') === '1') document.body.classList.add('menu-expanded');
    document.querySelectorAll('[data-menu-toggle]').forEach((b) => b.addEventListener('click', toggleMenu));
    document.querySelectorAll('[data-go]').forEach((b) => b.addEventListener('click', () => ACTIONS[b.dataset.go]()));
    $('shellScrim').addEventListener('click', closeLayer);
    document.querySelectorAll('[data-close-layer]').forEach((b) => b.addEventListener('click', closeLayer));

    const input = $('agentStandaloneInput');
    input.addEventListener('input', () => { grow(); updateSend(); });
    input.addEventListener('keydown', (e) => {
        // Enter sends, Shift+Enter is a new line, and an IME composing Arabic is never interrupted.
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); send(); }
    });
    input.addEventListener('focus', () => document.body.classList.add('composing'));
    input.addEventListener('blur', () => setTimeout(() => document.body.classList.remove('composing'), 150));
    $('homeComposer').addEventListener('submit', (e) => { e.preventDefault(); send(); });

    let uploadWithDraft = false;
    $('agentUploadPdfBtn').addEventListener('click', () => { uploadWithDraft = !!input.value.trim(); openFileChooser(); });
    const baseShowReader = window.showReaderView;
    window.showReaderView = function () {
        baseShowReader.apply(this, arguments);
        if (uploadWithDraft) {            // attach instead of leaving the question behind
            uploadWithDraft = false;
            const id = currentDocId;
            const name = String(currentFileName || '').replace(/\.pdf$/i, '');
            goHome('agent');
            attach(id);
            say('bot', t('added', { n: name }), { openDoc: id });
            return;
        }
        syncMode();
    };

    $('homeRecentBtn').addEventListener('click', openRecent);
    $('homeChipRemove').addEventListener('click', () => attach(''));
    $('recentBrowse').addEventListener('click', () => goHome('all'));
    $('recentDictate').addEventListener('click', () => { closeLayer(); toggleStandaloneAgentVoice(); });
    $('agentStandaloneMicBtn').addEventListener('click', () => toggleStandaloneAgentVoice());
    $('agentClearChatBtn').addEventListener('click', () => { _standaloneAgentMsgs = []; renderHome(); input.focus(); });

    $('returnToggle').addEventListener('click', () => {
        $('returnBar').dataset.keep = '1';
        togglePlay();
        setTimeout(updateReturnBar, 60);
    });
    $('returnOpen').addEventListener('click', () => { $('returnBar').dataset.keep = ''; openLibraryItem(currentDocId, false); });
    ['play', 'pause', 'ended'].forEach((name) => $('player').addEventListener(name, updateReturnBar));

    window.renderStandaloneAgentView = function () { renderHome(); };
    window.sendStandaloneAgentMessage = (text) => send(text);
    const baseLang = window.applyAppLang;
    window.applyAppLang = function () { baseLang.apply(this, arguments); paint(); renderHome(); updateReturnBar(); };
    new MutationObserver(syncMode).observe(appShell(), { attributes: true, attributeFilter: ['class'] });

    syncMode();
    renderHome();
    startup();
}

window.MnfzShell = { t, lang, paint, icon, openLayer, closeLayer, closeAll, attach, renderHome, STR, narrow };
init();
}());
