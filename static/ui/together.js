/* Read together: the shared page. It draws one book for whoever is in it and knows nothing about accounts or
 * networks: a "source" object supplies pages, notes and people, so the live app and the trial use the same screen.
 *
 * source.info()              -> { title, first, last, role, me }
 * source.page(n)             -> { image, width, height, words: [{ i, text, box, line }] }  (throws { message } if locked)
 * source.watch(on)           -> on.news({ notes, people }), on.state('live' | 'paused' | 'lost')
 * source.look(n)             the page I am on
 * source.write({ page, start, end, text, reply_to, ask }) -> note
 * source.remove(id)
 * source.assistants          optional [{ id, name }] the reader can ask while writing
 */
(function () {
'use strict';
const STR = {
    en: { page: 'Page {p} of {t}', next: 'Next page', prev: 'Previous page', notes: 'Notes on this page', add: 'Write a note', send: 'Send', cancel: 'Cancel',
        reply: 'Reply…', write: 'What do you want to say?', hint: 'Select words on the page to write a note on them. Everyone here sees it at once.',
        hintRead: 'You can read along here. Ask the person who shared this book if you want to write.', live: 'Live', paused: 'Live updates are resting.', wake: 'Continue',
        lost: 'Not connected. Trying again…', empty: 'No notes on this page yet.', del: 'Remove', you: 'You', withs: 'with {n}', now: 'now', min: '{n} min', here: '{n} is on page {p}', away: '{n} is not here now',
        news: '{n} wrote on page {p}', go: 'Show', ask: 'Ask:', failed: 'That was not sent. Try again.', note: 'Write a note', tooMany: 'Choose at most 40 words.', thinking: '{n} is reading…', theme: 'Light or dark', lang: 'العربية', assistant: 'Assistant' },
    ar: { page: 'صفحة {p} من {t}', next: 'الصفحة التالية', prev: 'الصفحة السابقة', notes: 'ملاحظات هذه الصفحة', add: 'اكتب ملاحظة', send: 'إرسال', cancel: 'إلغاء',
        reply: 'اكتب ردًا…', write: 'ماذا تريد أن تقول؟', hint: 'حدّد كلمات في الصفحة لتكتب ملاحظة عليها. يراها الجميع هنا فورًا.',
        hintRead: 'يمكنك القراءة هنا. اطلب ممن شارك الكتاب إن أردت الكتابة.', live: 'مباشر', paused: 'التحديث المباشر متوقف مؤقتًا.', wake: 'متابعة',
        lost: 'لا يوجد اتصال. نحاول مرة أخرى…', empty: 'لا توجد ملاحظات في هذه الصفحة بعد.', del: 'إزالة', you: 'أنت', withs: 'مع {n}', now: 'الآن', min: 'قبل {n} د', here: '{n} في صفحة {p}', away: '{n} غير موجود الآن',
        news: 'كتب {n} في صفحة {p}', go: 'عرض', ask: 'اسأل:', failed: 'لم تُرسل. حاول مرة أخرى.', note: 'اكتب ملاحظة', tooMany: 'اختر 40 كلمة على الأكثر.', thinking: '{n} يقرأ…', theme: 'فاتح أو داكن', lang: 'English', assistant: 'مساعد' },
};
const MAX_WORDS = 40;
const lang = () => (document.documentElement.lang === 'ar' ? 'ar' : 'en');
const t = (key, vars = {}) => (STR[lang()][key] || key).replace(/\{(\w)\}/g, (_, n) => vars[n] ?? '');
/* Text only: names, notes and book words are other people's and are never treated as markup. */
const h = (tag, props = {}, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
        if (v == null) continue;
        if (k === 'on') for (const [e, fn] of Object.entries(v)) node.addEventListener(e, fn);
        else if (k === 'style') for (const [p, x] of Object.entries(v)) node.style.setProperty(p, x);
        else if (k in node && k !== 'list') node[k] = v;
        else node.setAttribute(k, v);
    }
    node.append(...kids.filter((x) => x != null && x !== false));
    return node;
};
const arrow = (d) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', 20); s.setAttribute('class', 'tg-flip'); s.setAttribute('aria-hidden', 'true');
    s.innerHTML = `<path d="${d}" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>`; return s; };
const button = (label, run, cls = '') => h('button', { type: 'button', className: 'tg-btn ' + cls, textContent: label, on: { click: run } });
const logo = (href) => h(href ? 'a' : 'span', { className: 'tg-logo', href, 'aria-label': 'Mnfz' },
    h('img', { className: 'l', src: MnfzTogether.logos[0], alt: 'Mnfz' }), h('img', { className: 'd', src: MnfzTogether.logos[1], alt: 'Mnfz' }));

function mount(root, source, extras = {}) {
    const notes = new Map(), life = new AbortController();
    let info, people = [], page = 0, data = null, chosen = '', draft = null, state = 'live', first = true, turn = 0;
    const seen = [];                                   // the order people appeared decides their colour
    const colour = (id) => { if (!seen.includes(id)) seen.push(id); return `var(--p${seen.indexOf(id) % 6})`; };
    const canWrite = () => info && info.role !== 'read';
    const face = (p, cls = '') => h('span', { className: `tg-face ${p.kind} ${cls}`, style: { '--c': colour(p.id) }, textContent: [...(p.name || '?')][0].toUpperCase(), 'aria-hidden': 'true' });

    const title = h('h1', { className: 'tg-title', dir: 'auto' });
    const faces = h('div', { className: 'tg-people', role: 'list' });
    const label = h('b', { 'aria-live': 'polite' });
    const prev = h('button', { type: 'button', className: 'tg-btn icon', on: { click: () => show(page - 1) } }, arrow('M15 5l-7 7 7 7'));
    const next = h('button', { type: 'button', className: 'tg-btn icon', on: { click: () => show(page + 1) } }, arrow('M9 5l7 7-7 7'));
    const sheet = h('div', { className: 'tg-sheet' });
    const marks = h('div', { className: 'tg-marks' }), words = h('div', { className: 'tg-words' });
    const hint = h('p', { className: 'tg-hint' });
    const live = h('div', { className: 'tg-live', role: 'status' });
    const heading = h('h2');
    const add = button('', () => compose(null));
    const writer = h('div'), threads = h('div', { className: 'tg-list' }), empty = h('p', { className: 'tg-empty' });
    const say = h('div', { className: 'tg-say', role: 'status', hidden: true });
    const pop = button('', () => { const range = picked(); if (range) compose(range); }, 'go tg-pop');
    pop.hidden = true;
    pop.addEventListener('pointerdown', (e) => e.preventDefault());         // keep the selection
    const tools = h('div', { className: 'tg-people', style: { gap: '8px' } });
    const top = h('header', { className: 'tg-top' }, logo(extras.home), title, faces, tools);
    root.className = 'tg';
    root.replaceChildren(top, h('main', { className: 'tg-main' },
        h('section', {}, h('div', { className: 'tg-pager' }, prev, label, next), sheet, hint, extras.under),
        h('section', { className: 'tg-side' }, h('div', { className: 'tg-sidehead' }, heading, add), live, writer, threads, empty)), say);

    function words40(range) { return range && range[1] - range[0] + 1 > MAX_WORDS; }
    function picked() {
        const sel = window.getSelection();
        if (!sel.rangeCount || sel.isCollapsed) return null;
        const range = sel.getRangeAt(0);
        const hit = [...words.children].filter((el) => range.intersectsNode(el)
            && !(range.endContainer === el && range.endOffset === 0) && !(range.startContainer.parentNode === el && range.startOffset === el.textContent.length)
            && !(range.endContainer.parentNode === el && range.endOffset === 0)).map((el) => Number(el.dataset.i));
        return hit.length ? [Math.min(...hit), Math.max(...hit)] : null;
    }
    document.addEventListener('selectionchange', () => {
        const range = data && canWrite() ? picked() : null;
        pop.hidden = !range;
        if (!range) return;
        const end = words.querySelector(`[data-i="${range[1]}"]`);
        pop.textContent = words40(range) ? t('tooMany') : t('note');
        pop.disabled = words40(range);
        const x = Math.max(80, Math.min(sheet.clientWidth - 80, end.offsetLeft + end.offsetWidth / 2));
        pop.style.left = x + 'px';
        pop.style.top = Math.min(end.offsetTop + end.offsetHeight, sheet.clientHeight - 56) + 'px';
    }, { signal: life.signal });

    async function show(n, note = '') {
        if (n < info.first || n > info.last) return;
        const mine = ++turn;
        if (n !== page) { page = n; data = null; chosen = note; draft = null; drawWriter(); source.look(n); }
        chosen = note;
        chrome();
        drawNotes();
        try {
            const got = data || await source.page(n);
            if (mine !== turn) return;
            if (got !== data) { data = got; drawPage(); }
        } catch (err) {
            if (mine !== turn) return;
            sheet.style.aspectRatio = '';
            sheet.replaceChildren(h('div', { className: 'tg-locked' }, h('p', { textContent: err.message || t('lost') }), extras.locked?.(err)));
        }
        drawMarks();
        if (note) threads.querySelector(`[data-id="${CSS.escape(note)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }

    function drawPage() {
        sheet.style.aspectRatio = `${data.width} / ${data.height}`;
        words.replaceChildren(...data.words.filter((w) => w.box).map((w) => h('span', { textContent: w.text + ' ', 'data-i': w.i, style: {
            left: w.box[0] * 100 + '%', top: w.box[1] * 100 + '%', width: w.box[2] * 100 + '%', height: w.box[3] * 100 + '%',
            'font-size': (w.box[3] * data.height / data.width * 100 * 0.8).toFixed(3) + 'cqw' } })));
        sheet.replaceChildren(h('img', { src: data.image, alt: '', draggable: false }), marks, words, pop);
    }
    const roots = () => [...notes.values()].filter((n) => !n.reply_to && n.page === page).sort((a, b) => (a.start ?? 1e9) - (b.start ?? 1e9) || a.at - b.at);
    const replies = (id) => [...notes.values()].filter((n) => n.reply_to === id).sort((a, b) => a.at - b.at);

    function drawMarks() {
        if (!data) return;
        const out = [];
        const paint = (start, end, by, on) => {
            const lines = new Map();
            for (const w of data.words) if (w.i >= start && w.i <= end && w.box) {
                const key = String(w.line);
                const [x, y, W, H] = w.box, box = lines.get(key);
                lines.set(key, box ? [Math.min(box[0], x), Math.min(box[1], y), Math.max(box[2], x + W), Math.max(box[3], y + H)] : [x, y, x + W, y + H]);
            }
            for (const b of lines.values()) out.push(h('div', { className: `tg-mark ${by.kind} ${on ? 'on' : ''}`, style: { '--c': colour(by.id),
                left: b[0] * 100 + '%', top: b[1] * 100 + '%', width: (b[2] - b[0]) * 100 + '%', height: (b[3] - b[1]) * 100 + '%' } }));
        };
        for (const n of roots()) if (n.start != null) paint(n.start, n.end, n.by, n.id === chosen);
        if (draft && draft.range) paint(...draft.range, { id: info.me, kind: 'person' }, true);
        marks.replaceChildren(...out);
    }
    words.addEventListener('click', (e) => {                                 // tap marked words to find their note
        if (!window.getSelection().isCollapsed) return;
        const i = Number(e.target.dataset?.i);
        const hit = roots().filter((n) => n.start != null && n.start <= i && n.end >= i).sort((a, b) => (a.end - a.start) - (b.end - b.start))[0];
        if (hit) show(page, hit.id);
    });

    const ago = (at) => { const m = Math.floor((Date.now() / 1000 - at) / 60); return m < 1 ? t('now') : m < 60 ? t('min', { n: m }) : new Date(at * 1000).toLocaleString(lang() === 'ar' ? 'ar' : 'en', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }); };
    const nameOf = (by) => (by.id === info.me ? t('you') : by.name);
    function noteRow(n, fresh) {
        return h('div', { className: 'tg-note' + (fresh ? ' tg-new' : ''), 'data-note': n.id }, face(n.by),
            h('div', { className: 'who' }, h('b', { textContent: nameOf(n.by), dir: 'auto' }), n.by.with ? h('span', { textContent: t('withs', { n: n.by.with }), dir: 'auto' }) : null, h('time', { textContent: ago(n.at) }),
                canWrite() && (n.mine || info.role === 'owner') ? h('button', { type: 'button', className: 'del', textContent: t('del'), on: { click: (e) => { e.stopPropagation(); drop(n.id); } } }) : null),
            h('div', { className: 'body', textContent: n.text, dir: 'auto' }));
    }
    /* Patch rather than rebuild, so a reply someone is typing is never lost when news arrives. */
    function drawNotes(fresh = new Set()) {
        const list = roots();
        empty.hidden = list.length > 0;
        empty.textContent = t('empty');
        const keep = new Map([...threads.children].map((el) => [el.dataset.id, el]));
        list.forEach((n, at) => {
            let box = keep.get(n.id);
            if (!box) {
                box = h('article', { className: 'tg-thread', 'data-id': n.id, style: { '--c': colour(n.by.id) }, on: { click: (e) => { if (!e.target.closest('button,textarea')) { show(page, n.id); } } } },
                    n.quote ? h('q', { textContent: n.quote, dir: 'auto' }) : null, h('div', { className: 'tg-list' }), canWrite() ? replyBox(n.id) : null);
            }
            keep.delete(n.id);
            box.classList.toggle('on', n.id === chosen);
            box.querySelector('.tg-list').replaceChildren(...[n, ...replies(n.id)].map((x) => noteRow(x, fresh.has(x.id))));
            if (threads.children[at] !== box) threads.insertBefore(box, threads.children[at] || null);
        });
        keep.forEach((el) => el.remove());
    }
    const asked = new Set(extras.askByDefault ? (source.assistants || []).slice(0, 1).map((a) => a.id) : []);
    function askRow() {
        if (!source.assistants?.length) return null;
        return h('div', { className: 'tg-ask' }, t('ask'), ...source.assistants.map((a) => h('button', { type: 'button', className: 'tg-chip', 'data-ask': a.id, textContent: a.name[lang()] || a.name, 'aria-pressed': String(asked.has(a.id)),
            on: { click: () => { asked.has(a.id) ? asked.delete(a.id) : asked.add(a.id); root.querySelectorAll('[data-ask]').forEach((b) => b.setAttribute('aria-pressed', String(asked.has(b.dataset.ask)))); } } })));
    }
    async function send(body, area, sendButton) {
        const text = area.value.trim();
        if (!text || sendButton.disabled) return false;
        sendButton.disabled = true;
        try {
            const note = await source.write({ ...body, text, ask: [...asked] });
            area.value = '';
            if (note) { notes.set(note.id, note); chosen = note.reply_to || note.id; }
            return true;
        } catch (err) { tell(err.message || t('failed')); return false; } finally { sendButton.disabled = false; }
    }
    function replyBox(id) {
        const area = h('textarea', { rows: 1, placeholder: t('reply'), 'aria-label': t('reply'), dir: 'auto', maxLength: 1500 });
        const go = button(t('send'), async () => { if (await send({ page, reply_to: id }, area, go)) { grow(area); drawNotes(); drawMarks(); } });
        area.addEventListener('input', () => grow(area));
        area.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); go.click(); } });
        return h('div', { className: 'tg-reply' }, area, go);
    }
    const grow = (area) => { area.style.height = 'auto'; area.style.height = Math.min(area.scrollHeight + 2, 180) + 'px'; };

    function compose(range) {
        draft = { range };
        window.getSelection().removeAllRanges();
        drawWriter();
        drawMarks();
        writer.querySelector('textarea').focus();
    }
    function drawWriter() {
        if (!draft) { writer.replaceChildren(); return; }
        const { range } = draft;
        const area = h('textarea', { rows: 3, placeholder: t('write'), 'aria-label': t('write'), dir: 'auto', maxLength: 1500 });
        const go = button(t('send'), async () => { if (await send({ page, start: range?.[0], end: range?.[1] }, area, go)) { draft = null; drawWriter(); drawNotes(); drawMarks(); } }, 'go');
        area.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) go.click(); if (e.key === 'Escape') cancel(); });
        const cancel = () => { draft = null; drawWriter(); drawMarks(); };
        writer.replaceChildren(h('div', { className: 'tg-write floating tg-thread', style: { '--c': colour(info.me), cursor: 'auto' } },
            range ? h('q', { textContent: data.words.filter((w) => w.i >= range[0] && w.i <= range[1]).map((w) => w.text).join(' '), dir: 'auto' }) : null,
            area, askRow(), h('div', { className: 'row' }, button(t('cancel'), cancel), go)));
    }
    async function drop(id) {
        try { await source.remove(id); for (const n of [...notes.values()]) if (n.id === id || n.reply_to === id) notes.delete(n.id); drawNotes(); drawMarks(); } catch (err) { tell(err.message || t('failed')); }
    }
    let sayTimer;
    function tell(text, label2, run) {
        clearTimeout(sayTimer);
        say.replaceChildren(h('span', { textContent: text, dir: 'auto' }), run ? h('button', { type: 'button', textContent: label2, on: { click: () => { say.hidden = true; run(); } } }) : h('span'));
        say.hidden = false;
        sayTimer = setTimeout(() => { say.hidden = true; }, 7000);
    }
    function chrome() {
        title.textContent = info.title.replace(/\.pdf$/i, '');
        document.title = `${title.textContent} · Mnfz`;
        label.textContent = t('page', { p: page, t: info.last });
        prev.disabled = page <= info.first; next.disabled = page >= info.last;
        prev.setAttribute('aria-label', t('prev')); next.setAttribute('aria-label', t('next'));
        heading.textContent = t('notes'); add.textContent = t('add'); add.hidden = !canWrite();
        hint.textContent = canWrite() ? t('hint') : t('hintRead');
        const busy = people.find((p) => p.busy);
        live.className = 'tg-live' + (state === 'live' ? '' : ' off');
        live.replaceChildren(busy ? t('thinking', { n: busy.name }) : t(state), state === 'paused' ? h('button', { type: 'button', className: 'tg-link', textContent: t('wake'), on: { click: () => source.wake?.() } }) : '');
        faces.replaceChildren(...people.slice(0, 8).map((p) => {
            const text = p.id === info.me ? t('you') : p.here ? t('here', { n: p.name, p: p.here }) : t('away', { n: p.name });
            const el = face(p, (p.here || p.busy || p.id === info.me ? '' : 'away') + (p.busy ? ' busy' : ''));
            const box = h('span', { role: 'listitem', title: text, 'aria-label': text }, el);
            return box;
        }));
    }
    function setTools() { tools.replaceChildren(...(extras.tools?.({ relabel, info }) || [])); }
    function relabel() { threads.replaceChildren(); setTools(); drawWriter(); chrome(); drawNotes(); }

    const on = {
        news(update) {
            if (!info) return;
            const fresh = new Set();
            if (update.role && update.role !== info.role) { info.role = update.role; threads.replaceChildren(); }
            for (const n of update.notes || []) {
                if (n.deleted) { notes.delete(n.id); continue; }
                if (!notes.has(n.id) && !first && n.by.id !== info.me) fresh.add(n.id);
                notes.set(n.id, n);
            }
            if (update.people) { people = update.people; people.forEach((p) => colour(p.id)); }
            first = first && !update.notes;
            drawNotes(fresh); drawMarks(); chrome();
            const elsewhere = [...fresh].map((id) => notes.get(id)).filter((n) => n.page !== page).pop();
            if (elsewhere) tell(t('news', { n: elsewhere.by.name, p: elsewhere.page }), t('go'), () => show(elsewhere.page, elsewhere.reply_to || elsewhere.id));
        },
        state(next2) { if (next2 !== state) { state = next2; if (info) chrome(); } },
        tell,
        gone(message) { root.replaceChildren(h('main', { className: 'tg-home' }, logo(extras.home), h('h1', { textContent: message }))); },
    };
    (async () => {
        info = await source.info();
        people = info.people || [];
        people.forEach((p) => colour(p.id));
        setTools();
        source.watch(on);
        await show(info.first);
    })().catch((err) => on.gone(err.message || t('lost')));
    window.addEventListener('keydown', (e) => {
        if (e.target.closest?.('textarea,input,select,dialog') || e.metaKey || e.ctrlKey || e.altKey) return;
        const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
        if (step) show(page + (document.documentElement.dir === 'rtl' ? -step : step));
    }, { signal: life.signal });
    return { relabel, show, page: () => page, close: () => life.abort() };
}

function setLang(code) { document.documentElement.lang = code; document.documentElement.dir = code === 'ar' ? 'rtl' : 'ltr'; }
window.MnfzTogether = { mount, h, button, logo, setLang, lang, t, logos: ['/assets/mnfz-logo.png', '/assets/mnfz-logo-dark.png'] };
}());
