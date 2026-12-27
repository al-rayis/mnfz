/* Mnfz reader: exact margin notes, note tabs and sheet, long-document navigation, bounded rendering. */
(function () {
'use strict';
if (window.MNFZ_FEATURES && window.MNFZ_FEATURES.margins === false) { document.documentElement.dataset.margins = 'off'; return; }
const STR = {
    en: { go: 'Go to', page: 'Page', of: 'of {t}', chapters: 'Chapters', prevNote: 'Previous note', nextNote: 'Next note',
        filter: 'Show notes', all: 'All notes', mine: 'My notes', assistant: 'Suggestions', unplaced: 'Without a passage', hidden: 'Hidden', none: 'No notes',
        backTo: 'Back to page {p}', audio: 'Go to audio position', zoom: 'Zoom', zoomIn: 'Zoom in', zoomOut: 'Zoom out', paper: 'Paper',
        light: 'Light', warm: 'Warm paper', dark: 'Dark', close: 'Close', note: 'Note {n} of {t}', prev: 'Previous', next: 'Next',
        find: 'Find in document', assistLayer: 'Assistant notes', areaTitle: 'Mark an area for an assistant', areaPick: 'Drag a box around the figure.', areaWhich: 'Assistant', areaNone: 'Connect an assistant that may suggest marks first.', areaReady: 'Give the assistant this one-time code within 5 minutes:', areaBad: 'Draw a smaller box around one figure.', follow: 'Follow assistant for 60 seconds', several: '{n} notes', you: 'You', by: 'Suggested by {a}', verified: 'Verified by you', p: 'p. {p}', verify: 'Verify', copy: 'Edit a copy', hide: 'Hide',
        restore: 'Show again', dismiss: 'Dismiss', del: 'Delete', link: 'Copy link', attach: 'Choose passage', write: 'Write a note…',
        pick: 'Drag across the words for this note.', cancel: 'Cancel', save: 'Save copy', failed: 'That did not save. Try again.', resize: 'Resize notes', comfort: 'Reading comfort', draw: 'Draw', words: 'Highlight words', layers: 'Layers' },
    ar: { go: 'انتقال', page: 'صفحة', of: 'من {t}', chapters: 'الفصول', prevNote: 'الملاحظة السابقة', nextNote: 'الملاحظة التالية',
        filter: 'عرض الملاحظات', all: 'كل الملاحظات', mine: 'ملاحظاتي', assistant: 'الاقتراحات', unplaced: 'بلا مقطع', hidden: 'المخفية', none: 'لا توجد ملاحظات',
        backTo: 'العودة إلى صفحة {p}', audio: 'الانتقال إلى موضع الصوت', zoom: 'التكبير', zoomIn: 'تكبير', zoomOut: 'تصغير', paper: 'الورق',
        light: 'فاتح', warm: 'ورق دافئ', dark: 'داكن', close: 'إغلاق', note: 'ملاحظة {n} من {t}', prev: 'السابقة', next: 'التالية',
        find: 'بحث في المستند', assistLayer: 'ملاحظات المساعد', areaTitle: 'تحديد منطقة للمساعد', areaPick: 'اسحب مربعًا حول الشكل.', areaWhich: 'المساعد', areaNone: 'اربط أولًا مساعدًا يمكنه اقتراح الملاحظات.', areaReady: 'أعطِ المساعد هذا الرمز لمرة واحدة خلال 5 دقائق:', areaBad: 'ارسم مربعًا أصغر حول شكل واحد.', follow: 'متابعة المساعد لمدة 60 ثانية', several: '{n} ملاحظات', you: 'أنت', by: 'اقتراح من {a}', verified: 'تحققت منه', p: 'ص {p}', verify: 'تحقّق', copy: 'تعديل نسخة', hide: 'إخفاء',
        restore: 'إظهار', dismiss: 'تجاهل', del: 'حذف', link: 'نسخ الرابط', attach: 'اختيار المقطع', write: 'اكتب ملاحظة…',
        pick: 'اسحب فوق كلمات هذه الملاحظة.', cancel: 'إلغاء', save: 'حفظ النسخة', failed: 'لم يتم الحفظ. حاول مرة أخرى.', resize: 'تغيير حجم الملاحظات', comfort: 'راحة القراءة', draw: 'رسم', words: 'تظليل كلمات', layers: 'الطبقات' },
};
const t = (k, v) => (STR[document.documentElement.lang === 'ar' ? 'ar' : 'en'][k] || k).replace(/\{(\w)\}/g, (_, n) => v[n]);
const h = (tag, props = {}, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
        if (k === 'on') for (const [e, fn] of Object.entries(v)) node.addEventListener(e, fn);
        else if (k in node) node[k] = v;
        else node.setAttribute(k, v);
    }
    node.append(...kids.filter(Boolean));
    return node;
};
const btn = (label, run, props = {}) => h('button', { type: 'button', textContent: label, on: { click: run }, ...props });
const rtl = () => document.documentElement.dir === 'rtl';
// A side margin only when at least 640px of paper remains beside it (plan decision 2A).
const mode = () => (window.innerWidth >= 960 && viewer.clientWidth - marginWidth() - 32 >= 640 ? 'margin' : 'tabs');
const marginWidth = () => (window.innerWidth >= 1100 ? 296 : 236);

let assistantsHidden = localStorage.getItem('mnfz-assist-hidden') === '1';
let focusId = '', editNext = false, focusTimer = null;
let filter = 'all', zoom = 1, sheetId = '', reconnect = '', history_ = [], layoutQueued = false;
const layer = h('div', { className: 'note-margin' });

const isAssistant = (n) => n.origin === 'assistant';
const threadOf = (n) => (window.MnfzAnswers ? window.MnfzAnswers.parentOf(n) : null);      // an answer lives inside the note it answers
const placed = (n) => (Number.isInteger(n.startIdx) || (n.geometry && n.geometry.segments)) && n.anchor_state !== 'needs_selection';
/* Suggestions the reader has not decided on. They are reviewed one at a time, not shown as cards. Answers to a note stay with it. */
const undecided = (n) => isAssistant(n) && n.kind !== 'answer' && !['verified', 'hidden', 'dismissed'].includes(n.review);
const waiting = () => (assistantsHidden ? [] : stickyNotes.filter((n) => undecided(n) && n.page >= 1 && n.page <= pdfPages.length)
    .sort((a, b) => a.page - b.page || (a.startIdx ?? 1e9) - (b.startIdx ?? 1e9) || (a.id < b.id ? -1 : 1)));
function visibleNotes(marks = false) {
    const mineVisible = new Set((typeof getVisibleStickyNotes === 'function' ? getVisibleStickyNotes() : stickyNotes).map((n) => n.id));
    return stickyNotes.filter((n) => {
        if (filter === 'hidden') return n.review === 'hidden';
        if (n.review === 'hidden' || n.review === 'dismissed') return false;
        if (assistantsHidden && isAssistant(n)) return false;
        if (threadOf(n)) return false;
        if (!marks && filter !== 'assistant' && undecided(n)) return false;
        if (!isAssistant(n) && !mineVisible.has(n.id)) return false;
        if (filter === 'mine') return !isAssistant(n);
        if (filter === 'assistant') return isAssistant(n);
        if (filter === 'unplaced') return !placed(n);
        return true;
    });
}
/* Reading order: page, height on the page, first word, id. The same input always lays out the same way. */
function anchorY(n) {
    const data = pdfPages[n.page - 1];
    if (!data) return 0;
    const word = Number.isInteger(n.startIdx) ? data.words[n.startIdx] : null;
    if (word) return word.y0 / data.height;
    return n.bbox ? n.bbox[1] : 0;
}
const ordered = () => visibleNotes().filter((n) => n.page >= 1 && n.page <= pdfPages.length)
    .sort((a, b) => a.page - b.page || anchorY(a) - anchorY(b) || (a.startIdx || 0) - (b.startIdx || 0) || String(a.id).localeCompare(String(b.id)));

/* ── Page geometry ── */
window.effectivePageScale = function (data) {
    if (!data || !data.width) return SCALE;
    const reserve = !stickyNotes.length ? 0 : mode() === 'margin' ? marginWidth() : 40;
    const room = Math.max(240, viewer.clientWidth - 24 - reserve);
    return Math.min(SCALE, room / data.width) * zoom;
};
function position() {
    const top = viewer.scrollTop;
    for (let i = 1; i <= pdfPages.length; i++) {
        const wrap = pageDOM[i] && pageDOM[i].wrap;
        if (wrap && wrap.offsetTop + wrap.offsetHeight > top + 1) {
            return { page: i, frac: Math.max(0, (top - wrap.offsetTop) / wrap.offsetHeight) };
        }
    }
    return { page: 1, frac: 0 };
}
function restore(pos, offset = 0) {
    const wrap = pageDOM[pos.page] && pageDOM[pos.page].wrap;
    if (wrap) viewer.scrollTo({ top: wrap.offsetTop + pos.frac * wrap.offsetHeight - offset, behavior: 'instant' });
}
function release(n) {
    const pd = pageDOM[n];
    if (pd && pd.inFlight) _pageFetchControllers.get(n)?.abort();      // stop downloading a page scrolled past
    if (!pd || !pd.rendered || pd.inFlight) return;
    if (pd.blobUrl) { URL.revokeObjectURL(pd.blobUrl); pd.blobUrl = null; }
    if (pd.pageImage) pd.pageImage.removeAttribute('src');
    if (pd.canvas) { pd.canvas.width = 0; pd.canvas.height = 0; }
    pd.wordLayer.replaceChildren();
    pd.wrap.querySelector('.assist-svg')?.remove();
    pd.wordBoxes = []; pd.speakable = []; pd.speakMap = [];
    pd.rendered = false;
    pd.wrap.classList.add('loading');
}
/* The pages that belong in memory: those around the reader and the one being read aloud.
   Loading and releasing both use this list. If they disagree, a page is fetched, dropped and fetched again forever. */
let asked = 0;                 // a page something is about to use (resume, jump, read aloud), wherever the reader is
const asking = new Set();      // the same, while the page is still loading
let pumping = false;           // true while the queue asks for pages near the reader
function wantedPages() {
    const text = document.body.classList.contains('text-view');        // Text view shows words, not page pictures
    const keep = new Set(text ? [] : _visiblePages), total = pdfPages.length;
    if (!total) return keep;
    const here = position().page;
    const add = (n, room = true) => { if (room && n >= 1 && n <= total) keep.add(n); };
    if (text) { /* only the page being read aloud, below */ } else if (window.innerWidth < 600) {                 // the plan's phone limit: three full pages, visible ones first
        for (const n of [here, here + 1, here - 1]) add(n, keep.size < 3);
    } else {
        const near = window.innerWidth < 1100 ? 2 : 4;
        for (let n = here - near; n <= here + near; n++) add(n);
    }
    if (isPlaying) add(currentPage);
    if (asked) add(asked);
    asking.forEach((n) => add(n));
    return keep;
}
function prune() {
    if (!pdfPages.length) return;
    const keep = wantedPages();
    for (const key of Object.keys(pageDOM)) if (!keep.has(Number(key))) release(Number(key));
}
window.getPriorityPageWindow = wantedPages;
function sizePages() {
    for (let i = 1; i <= pdfPages.length; i++) {
        const pd = pageDOM[i], data = pdfPages[i - 1];
        if (!pd) continue;
        const scale = effectivePageScale(data);
        const width = Math.floor(data.width * scale) + 'px';
        if (pd.wrap.style.width === width) continue;
        release(i);
        pd.wrap.style.width = width;
        pd.wrap.style.height = Math.floor(data.height * scale) + 'px';
    }
}
function relayout() {
    if (!pdfPages.length || !pageDOM[1]) return;
    const pos = position();
    const has = stickyNotes.length > 0;
    viewer.classList.toggle('has-margin', has && mode() === 'margin');
    viewer.classList.toggle('has-tabs', has && mode() === 'tabs');
    viewer.style.setProperty('--margin-w', marginWidth() + 'px');
    viewer.style.overflowX = zoom > 1 ? 'auto' : '';
    sizePages();
    restore(pos);
    if (mode() === 'margin') closeSheet();
    flushVisiblePageQueue();
    queueLayout();
}

/* ── Note cards ── */
async function review(note, action, text) {
    try {
        const res = await fetch(`/user/notes/${encodeURIComponent(note.id)}/review`, {
            method: 'POST', credentials: 'same-origin', headers: _workspaceHeaders(), body: JSON.stringify({ action, text: text || '' }) });
        if (!res.ok) throw new Error();
        const data = await res.json();
        if (action === 'dismiss') stickyNotes = stickyNotes.filter((n) => n.id !== note.id);
        else Object.assign(note, { review: data.review, rev: data.rev });
        await syncStickyNotesToServer(currentDocId);
        repaint();
        window.MnfzAnswers?.refresh();
        return data;
    } catch (_) { setStatus(t('failed'), 'err'); return null; }
}
function card(note) {
    const assistant = isAssistant(note);
    const who = !assistant ? t('you') : note.review === 'verified' ? `${t('by', { a: note.author })} · ${t('verified')}` : t('by', { a: note.author });
    const box = h('article', { className: 'note-card' + (assistant ? ' assistant' : ''), 'data-note': note.id },
        h('div', { className: 'note-meta' }, h('span', { textContent: who, dir: 'auto' }), h('span', { textContent: t('p', { p: note.page }) })));
    if (note.quote) box.append(btn('“' + note.quote + '”', () => jump(note.id), { className: 'note-quote', dir: 'auto' }));
    const actions = h('div', { className: 'note-actions' });
    if (assistant) {
        const body = h('div', { className: 'note-body', dir: 'auto', textContent: note.text || note.reason || '' });
        box.append(body);
        if (window.MnfzAnswers?.linksOf(note).length) box.append(window.MnfzAnswers.linkList(note));
        if (note.review !== 'verified' && note.review !== 'hidden') actions.append(btn(t('verify'), () => review(note, 'verify')));
        actions.append(btn(t('copy'), () => {
            const edit = h('textarea', { dir: 'auto', value: note.text || '', 'aria-label': t('copy') });
            body.replaceWith(edit);
            actions.replaceChildren(btn(t('save'), () => review(note, 'edit', edit.value)), btn(t('cancel'), repaint));
            edit.focus();
            queueLayout(false);
        }));
        actions.append(note.review === 'hidden' ? btn(t('restore'), () => review(note, 'restore')) : btn(t('hide'), () => review(note, 'hide')));
        actions.append(btn(t('dismiss'), () => review(note, 'dismiss')));
    } else {
        box.append(h('textarea', { dir: 'auto', value: note.text || '', rows: 2, placeholder: t('write'), 'aria-label': t('write'),
            on: { input: (e) => { const live = stickyNotes.find((x) => x.id === note.id) || note; live.text = e.target.value; live.ts = Date.now(); saveStickyNotes(); },
                  blur: () => queueLayout() } }));
        if (!placed(note)) actions.append(btn(t('attach'), () => startReconnect(note.id)));
        actions.append(btn(t('link'), () => copyStickyNoteDeepLink(note.id)), btn(t('del'), () => deleteStickyNote(note.id)));
    }
    box.append(actions);
    if (!assistant && window.MnfzAnswers) {
        if (window.MnfzAnswers.linksOf(note).length) box.append(window.MnfzAnswers.linkList(note));      // the reader's own copy of an answer
        if (!assistantsHidden) box.append(...window.MnfzAnswers.preview(note));
    }
    return box;
}

/* Plan §4: cards sit level with their words, push down, walk back up from the page bottom, and group when a page is full. */
const EDGE = 12, GAP = 8, GROUP_H = 44, TAB = 44;
const cache = new Map();                 // note id -> card or tab, so typing and focus survive re-layout
const leaders = h('div', { className: 'note-leaders' });
let openGroup = '';

function nodeFor(note, all) {
    const sig = JSON.stringify([mode(), document.documentElement.lang, note.text, note.quote, note.review, note.anchor_state, note.page, note.startIdx, note.author, all.indexOf(note), all.length,
        assistantsHidden, window.MnfzAnswers ? window.MnfzAnswers.answersTo(note).map((a) => [a.id, a.review, a.text]) : 0]);
    let entry = cache.get(note.id);
    const writing = entry && document.activeElement && document.activeElement.tagName === 'TEXTAREA' && entry.node.contains(document.activeElement);
    if (!entry || (entry.sig !== sig && !writing)) {
        const node = mode() === 'margin' ? card(note) : h('button', { type: 'button', className: 'note-tab' + (isAssistant(note) ? ' assistant' : '') + (!assistantsHidden && window.MnfzAnswers?.answersTo(note).length ? ' answered' : ''),
            'data-note': note.id, innerHTML: `<i>${all.indexOf(note) + 1}</i>`, 'aria-label': t('note', { n: all.indexOf(note) + 1, t: all.length }),
            on: { click: () => openSheet(note.id) } });
        entry = { sig, node };
        cache.set(note.id, entry);
    }
    return entry.node;
}
/* The closest neighbours merge first, so groups stay near their passages. */
function groupToFit(items, room, gap, height) {
    const total = () => items.reduce((sum, it) => sum + it.h, 0) + gap * Math.max(0, items.length - 1);
    while (items.length > 1 && total() > room) {
        let at = 0;
        for (let i = 1; i < items.length - 1; i++) if (items[i + 1].y - items[i].y < items[at + 1].y - items[at].y) at = i;
        items.splice(at, 2, { notes: [...items[at].notes, ...items[at + 1].notes], y: items[at].y, h: height });
    }
    return items;
}
function place(items, top, bottom, gap) {
    let floor = top;
    for (const it of items) { it.top = Math.max(top, it.y - it.h / 2, floor); floor = it.top + it.h + gap; }
    let ceiling = bottom;
    for (let i = items.length - 1; i >= 0; i--) {
        items[i].top = Math.max(top, Math.min(items[i].top, ceiling - items[i].h));
        ceiling = items[i].top - gap;
    }
    return items;
}
function groupNode(item) {
    const key = item.notes.map((n) => n.id).join('|');
    const open = openGroup === key || item.notes.some((n) => n.id === focusId);
    if (!open) {
        return btn(t('several', { n: item.notes.length }), () => { openGroup = key; queueLayout(false); },
            { className: 'note-card note-group', 'data-group': String(item.notes.length), 'aria-expanded': 'false' });
    }
    openGroup = key;
    return h('div', { className: 'note-panel', 'data-group': String(item.notes.length) },
        btn(t('close'), () => { openGroup = ''; focusId = ''; queueLayout(false); }, { className: 'note-panel-close' }),
        ...item.notes.map((n) => nodeFor(n, item.notes)));
}
function leader(wrap, anchorY, left, width, centre) {
    const from = rtl() ? wrap.offsetLeft : wrap.offsetLeft + wrap.offsetWidth;
    const to = rtl() ? left + width : left;
    if (Math.abs(to - from) < 2) return null;
    const top = Math.min(anchorY, centre) - 1, height = Math.abs(centre - anchorY) + 2;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    Object.assign(svg.style, { left: Math.min(from, to) + 'px', top: top + 'px', width: Math.abs(to - from) + 'px', height: height + 'px' });
    const line = document.createElementNS(svg.namespaceURI, 'line');
    const [y1, y2] = rtl() ? [centre - top, anchorY - top] : [anchorY - top, centre - top];
    Object.entries({ x1: 0, y1, x2: Math.abs(to - from), y2 }).forEach(([k, v]) => line.setAttribute(k, v));
    svg.append(line);
    return svg;
}
function layout(rebuild = true) {
    layoutQueued = false;
    if (!document.body.classList.contains('reader-active') || !pdfPages.length || !pageDOM[1]) { layer.remove(); leaders.remove(); return; }
    if (layer.parentNode !== viewer) viewer.append(leaders, layer);
    const typing = layer.contains(document.activeElement) && document.activeElement.tagName === 'TEXTAREA';
    const all = ordered();
    const here = position().page;
    const near = all.filter((n) => n.page >= here - 2 && n.page <= here + 4);   // bounded however many notes exist
    if (typing) return;                                         // never move a card from under the keyboard
    const wide = mode() === 'margin';
    const width = wide ? marginWidth() - 24 : 36;
    const gap = wide ? GAP : 2;
    // Measure every card before deciding what to group.
    const measured = near.map((n) => {
        const node = nodeFor(n, all);
        node.style.width = width + 'px';
        if (!node.isConnected) layer.append(node);
        return [n.id, wide ? node.offsetHeight || GROUP_H : TAB];
    });
    const heights = new Map(measured);
    const nodes = [], lines = [];
    for (const page of [...new Set(near.map((n) => n.page))]) {
        const wrap = pageDOM[page].wrap;
        const items = near.filter((n) => n.page === page).map((n) => ({ notes: [n], y: anchorY(n) * wrap.offsetHeight, h: heights.get(n.id) }));
        const room = wrap.offsetHeight - 2 * EDGE;
        groupToFit(items, room, gap, wide ? GROUP_H : TAB);
        for (const it of items) {
            if (it.notes.length === 1) it.node = nodeFor(it.notes[0], all);
            else {
                const first = it.notes[0];
                const key = `g:${mode()}:${document.documentElement.lang}:${openGroup}:${focusId}:${it.notes.map((n) => n.id).join()}`;
                if (!cache.has(key)) {
                    cache.set(key, { node: wide ? groupNode(it) : btn('', () => openSheet(first.id), { className: 'note-tab', 'data-group': String(it.notes.length),
                        'data-note': first.id, innerHTML: `<i>${it.notes.length}+</i>`, 'aria-label': t('several', { n: it.notes.length }) }) });
                }
                it.node = cache.get(key).node;
            }
        }
        const left = rtl() ? wrap.offsetLeft - width - (wide ? 12 : 2) : wrap.offsetLeft + wrap.offsetWidth + (wide ? 12 : 2);
        for (const it of items) {
            it.node.__note = it.notes[0];
            Object.assign(it.node.style, { left: left + 'px', width: width + 'px' });
            if (!it.node.isConnected) layer.append(it.node);
            if (it.node.classList.contains('note-panel')) it.h = it.node.offsetHeight;
        }
        for (const it of place(items, EDGE, wrap.offsetHeight - EDGE, gap)) {
            it.node.style.top = (wrap.offsetTop + it.top) + 'px';
            nodes.push(it.node);
            if (wide) lines.push(leader(wrap, wrap.offsetTop + it.y, left, width, wrap.offsetTop + it.top + Math.min(it.h / 2, 24)));
        }
    }
    // Leave the DOM alone when nothing moved in or out, so a tap in progress is never swallowed.
    if (nodes.length !== layer.children.length || nodes.some((n, i) => layer.children[i] !== n)) layer.replaceChildren(...nodes);
    if (cache.size > 200) cache.clear();
    leaders.replaceChildren(...lines.filter(Boolean));
    for (const node of layer.querySelectorAll('[data-note]')) node.classList.toggle('focused', node.dataset.note === focusId);
    if (editNext) {
        const field = layer.querySelector(`[data-note="${CSS.escape(focusId)}"] textarea`);
        if (field) { editNext = false; field.focus({ preventScroll: true }); }
    }
    for (let page = here - 2; page <= here + 4; page++) drawShapes(page);
}
function queueLayout(rebuild = true) {
    window.MnfzReading?.count();
    if (layoutQueued) return;
    layoutQueued = true;
    requestAnimationFrame(() => layout(rebuild));
}
function drawShapes(page) {
    const pd = pageDOM[page];
    if (!pd) return;
    pd.wrap.querySelector('.assist-svg')?.remove();
    const shapes = visibleNotes(true).filter((n) => n.page === page && n.geometry && n.geometry.segments);
    if (!shapes.length) return;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'assist-svg');
    svg.setAttribute('viewBox', '0 0 1 1');
    svg.setAttribute('preserveAspectRatio', 'none');
    for (const note of shapes) for (const seg of note.geometry.segments) {
        const box = note.geometry.shape === 'box';
        const el = document.createElementNS(svg.namespaceURI, box ? 'rect' : 'line');
        (box ? ['x', 'y', 'width', 'height'] : ['x1', 'y1', 'x2', 'y2']).forEach((a, i) => el.setAttribute(a, seg[i]));
        svg.append(el);
    }
    pd.wrap.append(svg);
}
const basePaint = window.paintStickyHighlightsOnPage;
window.paintStickyHighlightsOnPage = function (page) {
    basePaint(page);
    const boxes = (pageDOM[page] && pageDOM[page].wordBoxes) || [];
    boxes.forEach((b) => b && b.classList.remove('hl-assist'));
    const mine = new Set(), theirs = new Set();
    for (const n of stickyNotes) {
        if (n.page !== page || !Number.isInteger(n.startIdx)) continue;
        const set = isAssistant(n) ? theirs : mine;
        for (let i = n.startIdx; i <= (Number.isInteger(n.endIdx) ? n.endIdx : n.startIdx); i++) set.add(i);
    }
    const shown = new Set(visibleNotes(true).filter((n) => n.page === page && isAssistant(n) && n.kind !== 'shape').map((n) => n.startIdx));
    for (const i of theirs) {
        if (!boxes[i] || mine.has(i)) continue;
        boxes[i].classList.remove('hl-auto-match');
        boxes[i].classList.remove('hl-red-note');
    }
    for (const n of stickyNotes) {
        if (n.page !== page || !isAssistant(n) || n.kind === 'shape' || !shown.has(n.startIdx)) continue;
        for (let i = n.startIdx; i <= n.endIdx; i++) boxes[i]?.classList.add('hl-assist');
    }
};
function repaint() {
    window.MnfzText?.paint();
    for (const key of Object.keys(pageDOM)) if (pageDOM[key].rendered) paintStickyHighlightsOnPage(Number(key));
    queueLayout();
    if (sheetId) openSheet(sheetId);
}
window.renderStickyNotesRail = function (focusId) {
    const want = stickyNotes.length > 0;
    if (want !== (viewer.classList.contains('has-margin') || viewer.classList.contains('has-tabs'))) relayout();
    queueLayout();
    window.MnfzAnswers?.refresh();
    if (focusId) setTimeout(() => jump(focusId, true), 60);
    else if (sheetId) openSheet(sheetId);
};

/* ── Narrow screens: a resizable, swipeable sheet that never covers the passage ── */
let sheet, sheetBody, sheetCount, sheetHeight = 40;
function fitViewer() {
    viewer.style.removeProperty('height');
    viewer.style.removeProperty('max-height');
    if (!sheet || sheet.hidden) return;
    const box = viewer.getBoundingClientRect();
    const limit = sheet.getBoundingClientRect().top;
    if (box.bottom > limit) {
        viewer.style.setProperty('height', (limit - box.top) + 'px', 'important');
        viewer.style.setProperty('max-height', (limit - box.top) + 'px', 'important');
    }
}
function buildSheet() {
    sheetBody = h('div', { className: 'note-sheet-body' });
    sheetCount = h('span', { role: 'status' });
    const grip = h('button', { type: 'button', className: 'note-grip', 'aria-label': t('resize') });
    const size = (v) => { sheetHeight = Math.max(28, Math.min(64, v)); sheet.style.height = sheetHeight + 'dvh'; fitViewer(); };
    grip.addEventListener('pointerdown', (e) => {
        grip.setPointerCapture(e.pointerId);
        const move = (ev) => size((window.innerHeight - ev.clientY) / window.innerHeight * 100);
        const up = () => { grip.removeEventListener('pointermove', move); grip.removeEventListener('pointerup', up); };
        grip.addEventListener('pointermove', move);
        grip.addEventListener('pointerup', up);
    });
    grip.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); size(sheetHeight + (e.key === 'ArrowUp' ? 8 : -8)); }
    });
    const icon = (name, label, run) => h('button', { type: 'button', className: 'h2-icon', textContent: name, 'aria-label': label, on: { click: run } });
    sheet = h('section', { className: 'note-sheet', id: 'noteSheet', hidden: true }, grip,
        h('div', { className: 'note-sheet-bar' }, icon('‹', t('prev'), () => step(-1)), sheetCount, icon('›', t('next'), () => step(1)), icon('×', t('close'), closeSheet)),
        sheetBody);
    let startX = null, startY = 0;
    sheetBody.addEventListener('touchstart', (e) => { startX = e.touches[0].clientX; startY = e.touches[0].clientY; }, { passive: true });
    sheetBody.addEventListener('touchend', (e) => {
        if (startX === null) return;
        const dx = e.changedTouches[0].clientX - startX, dy = e.changedTouches[0].clientY - startY;
        startX = null;
        if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) step((dx < 0) !== rtl() ? 1 : -1);
    });
    sheet.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeSheet(); });
    document.body.append(sheet);
}
function openSheet(id) {
    const all = ordered();
    const at = all.findIndex((n) => n.id === id);
    if (at < 0) return closeSheet();
    if (!sheet) buildSheet();
    const same = sheetId === id;
    sheetId = id;
    sheetCount.textContent = t('note', { n: at + 1, t: all.length });
    if (!(sheetBody.contains(document.activeElement) && document.activeElement.tagName === 'TEXTAREA')) sheetBody.replaceChildren(card(all[at]));
    sheet.hidden = false;
    fitViewer();
    if (!same) show(all[at]);
}
function closeSheet() {
    sheetId = '';
    if (sheet) sheet.hidden = true;
    fitViewer();
}
function step(by) {
    const all = ordered();
    if (!all.length) return;
    let at = all.findIndex((n) => n.id === sheetId);
    if (at < 0) {
        const pos = position();
        at = all.findIndex((n) => n.page > pos.page || (n.page === pos.page && anchorY(n) >= pos.frac));
        at = (at < 0 ? all.length : at) - (by > 0 ? 1 : 0);
    }
    const note = all[(at + by + all.length) % all.length];
    if (sheetId) openSheet(note.id); else jump(note.id);
}

/* ── Jumps, reconnect, go-to ── */
function remember() {
    history_.push(position());
    if (history_.length > 20) history_.shift();
}
function show(note) {
    const wrap = pageDOM[note.page] && pageDOM[note.page].wrap;
    if (!wrap) return;
    restore({ page: note.page, frac: anchorY(note) }, viewer.clientHeight * 0.3);
    renderPageInto(note.page).then(() => {
        paintStickyHighlightsOnPage(note.page);
        const boxes = pageDOM[note.page].wordBoxes || [];
        for (let i = note.startIdx; Number.isInteger(i) && i <= note.endIdx; i++) boxes[i]?.classList.add('hl-red-pulse');
        setTimeout(() => boxes.forEach((b) => b && b.classList.remove('hl-red-pulse')), 1200);
        queueLayout();
    });
    pinVisiblePage(note.page);
}
function jump(id, edit) {
    const found = stickyNotes.find((n) => n.id === id);
    const note = found && (threadOf(found) || found);
    if (!note || !pdfPages.length) return;
    id = note.id;
    if (window.MnfzText?.on) window.MnfzReading.setView('page', true);      // the reader's own choice of view is kept
    remember();
    show(note);
    if (mode() === 'tabs') { if (edit || !sheetId) openSheet(id); return; }
    focusId = id;
    editNext = !!edit;
    clearTimeout(focusTimer);
    focusTimer = setTimeout(() => { focusId = ''; queueLayout(false); }, 4000);
    queueLayout();
}
window.jumpToStickyNote = async (id) => jump(id);
/* A link to a note opens that note; one still waiting for a decision opens in the suggestion panel. */
window.highlightStickyNoteCard = (id) => { if (waiting().some((n) => n.id === id)) window.MnfzReading?.review(id); else jump(id); };

let hint;
function startReconnect(id) {
    const note = stickyNotes.find((n) => n.id === id);
    if (!note) return;
    closeSheet();
    reconnect = id;
    show({ ...note, startIdx: null });
    if (!penModeActive) togglePenMode(true);
    hint = h('div', { className: 'reconnect-hint', role: 'status' }, h('span', { textContent: t('pick') }), btn(t('cancel'), endReconnect, { className: 'h2-btn' }));
    document.body.append(hint);
}
function endReconnect() {
    reconnect = '';
    hint?.remove();
    if (penModeActive) togglePenMode(false);
}
/* A selection made while reconnecting moves the old note instead of creating another. */
function claim(page, start, end, quote) {
    const note = reconnect && stickyNotes.find((n) => n.id === reconnect);
    if (!note) return false;
    Object.assign(note, { page, startIdx: start, endIdx: end, quote: quote.slice(0, 600), anchor_state: 'legacy', ts: Date.now() });
    paintPenPreview(page, -1, -2);
    endReconnect();
    saveStickyNotes();
    repaint();
    paintStickyHighlightsOnPage(page);
    setTimeout(() => jump(note.id, true), 80);        // now write the note beside its words
    return true;
}
/* Touch keeps reporting the first word it pressed, so follow the finger instead. */
viewer.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'touch' || !penModeActive || !_penDrag) return;
    const word = document.elementFromPoint(e.clientX, e.clientY)?.closest('.word-box[data-page][data-widx]');
    if (!word || Number(word.dataset.page) !== _penDrag.page) return;
    _penDrag.endIdx = Number(word.dataset.widx);
    paintPenPreview(_penDrag.page, _penDrag.startIdx, _penDrag.endIdx);
});

async function chapters() {
    const out = [];
    try {
        const walk = async (items, depth) => {
            for (const item of items || []) {
                if (out.length >= 300) return;
                const dest = typeof item.dest === 'string' ? await pdfDoc.getDestination(item.dest) : item.dest;
                if (dest) out.push({ title: '  '.repeat(depth) + item.title, page: (await pdfDoc.getPageIndex(dest[0])) + 1 });
                if (depth < 2) await walk(item.items, depth + 1);
            }
        };
        if (pdfDoc) await walk(await pdfDoc.getOutline(), 0);
        if (!out.length && currentDocId) {
            const res = await fetch(`/api/docs/${encodeURIComponent(serverPdfDocId || currentDocId)}/chapters`, { headers: _workspaceHeaders() });
            if (res.ok) out.push(...((await res.json()).chapters || []).map((c) => ({ title: c.title, page: Number(c.page_num || c.page) })));
        }
    } catch (_) {}
    return out.filter((c) => c.page >= 1 && c.page <= pdfPages.length);
}
function goPage(page) {
    const n = Math.max(1, Math.min(pdfPages.length, Math.round(page) || 1));
    if (position().page !== n) remember();
    restore({ page: n, frac: 0 });
    pinVisiblePage(n);
    if (window.MnfzText?.on) { window.MnfzText.go(n); return; }
    renderPageInto(n).then(() => queueLayout());
}
function paper(name) {
    document.documentElement.setAttribute('data-theme', name === 'dark' ? 'dark' : 'light');
    document.documentElement.setAttribute('data-paper', name === 'warm' ? 'warm' : '');
    try { localStorage.setItem('mnfz-m3-theme', name === 'dark' ? 'dark' : 'light'); localStorage.setItem('mnfz-paper', name === 'warm' ? 'warm' : ''); } catch (_) {}
    saveUserPreferences();
}
function setZoom(value) {
    zoom = Math.max(0.8, Math.min(2.5, Math.round(value * 100) / 100));
    relayout();
}

let go;
function openGoTo() {
    if (!pdfPages.length) return;
    if (!go) {
        go = h('div', { className: 'h2-sheet', id: 'gotoSheet', hidden: true, role: 'dialog', 'data-sheet': '', 'aria-labelledby': 'gotoTitle' });
        document.body.append(go);
    }
    const total = pdfPages.length, here = position().page;
    const close = () => window.MnfzShell.closeLayer();
    const then = (fn) => () => { close(); setTimeout(fn, 60); };
    const scrub = h('input', { type: 'range', min: 1, max: total, value: here, 'aria-label': t('page') });
    const number = h('input', { type: 'number', className: 'cn-field', min: 1, max: total, value: here, inputMode: 'numeric', 'aria-label': t('page') });
    const preview = h('div', { className: 'goto-preview', role: 'status' });
    let marks = [];
    const describe = () => {
        const page = Number(scrub.value);
        const chapter = [...marks].reverse().find((c) => c.page <= page);
        const count = visibleNotes().filter((n) => n.page === page).length;
        preview.textContent = [`${t('page')} ${page} ${t('of', { t: total })}`, chapter ? chapter.title.trim() : '', count ? t('several', { n: count }) : ''].filter(Boolean).join(' · ');
    };
    scrub.addEventListener('input', () => { number.value = scrub.value; describe(); });
    describe();
    scrub.addEventListener('change', () => { goPage(Number(scrub.value)); });
    // "change" already fires on Enter and on leaving the field; Enter also closes the panel.
    number.addEventListener('change', () => { scrub.value = number.value; goPage(Number(number.value)); });
    number.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); then(() => goPage(Number(number.value)))(); } });
    const list = h('select', { className: 'cn-field', 'aria-label': t('chapters'), hidden: true });
    chapters().then((items) => {
        if (!items.length) return;
        marks = items;
        describe();
        list.append(h('option', { value: '', textContent: t('chapters') }), ...items.map((c) => h('option', { value: c.page, textContent: c.title })));
        list.hidden = false;
    });
    list.addEventListener('change', () => { if (list.value) then(() => goPage(Number(list.value)))(); });
    const which = h('select', { className: 'cn-field', 'aria-label': t('filter') },
        ...['all', 'mine', 'assistant', 'unplaced', 'hidden'].map((v) => h('option', { value: v, textContent: t(v), selected: v === filter })));
    which.addEventListener('change', () => { filter = which.value; closeSheet(); repaint(); });
    const last = history_[history_.length - 1];
    const audioBusy = isPlaying || !!viewer.querySelector('.word-box.hl-word');
    go.replaceChildren(...[
        h('header', {}, h('h2', { id: 'gotoTitle', textContent: t('go') }), h('button', { type: 'button', className: 'h2-icon', innerHTML: window.MnfzShell.icon('close'), 'aria-label': t('close'), on: { click: close } })),
        h('div', { className: 'goto-row' }, scrub, number, h('span', { textContent: t('of', { t: total }) })),
        preview,
        btn(t('find'), then(() => { document.body.classList.add('show-find'); document.getElementById('librarySearchInput')?.focus(); }), { className: 'h2-btn', id: 'gotoFind' }),
        list,
        h('div', { className: 'goto-row' }, btn(t('prevNote'), then(() => step(-1)), { className: 'h2-btn', disabled: !ordered().length }),
            btn(t('nextNote'), then(() => step(1)), { className: 'h2-btn', disabled: !ordered().length })),
        which,
        window.MnfzAnswers ? btn(window.MnfzAnswers.title(), then(() => window.MnfzAnswers.open()), { className: 'h2-btn', id: 'gotoAnswers' }) : null,
        h('div', { className: 'goto-row' },
            btn(last ? t('backTo', { p: last.page }) : t('backTo', { p: here }), then(() => { const pos = history_.pop(); if (pos) { restore(pos); pinVisiblePage(pos.page); if (window.MnfzText?.on) window.MnfzText.go(pos.page); else renderPageInto(pos.page); } }), { className: 'h2-btn', disabled: !last, id: 'gotoBack' }),
            btn(t('audio'), then(() => { remember(); if (window.MnfzText?.on) { window.MnfzText.go(currentPage, speakMap[currentHLIdx]); return; } restore({ page: currentPage, frac: 0 }); renderPageInto(currentPage).then(() => viewer.querySelector('.word-box.hl-word')?.scrollIntoView({ block: 'center' })); }), { className: 'h2-btn', disabled: !audioBusy })),
        h('div', { className: 'goto-row', id: 'gotoTools' }, btn(t('draw'), then(() => activateRadialTool('up')), { className: 'h2-btn' }), btn(t('words'), then(() => togglePenMode(true)), { className: 'h2-btn' }),
            btn(t('layers'), then(() => toggleLayersDrawer(true)), { className: 'h2-btn' }), btn(t('comfort'), then(() => window.MnfzReading.comfort()), { className: 'h2-btn' })),
        h('label', { className: 'cn-check' }, h('input', { type: 'checkbox', checked: !assistantsHidden, on: { change: (e) => setAssistants(!e.target.checked) } }), h('span', { textContent: t('assistLayer') })),
        window.MNFZ_FEATURES?.follow && isSignedIn() && !isDesktop ? btn(t('follow'), then(() => window.MnfzSync.follow()), { className: 'h2-btn' }) : null,
        isSignedIn() && !isDesktop ? btn(t('areaTitle'), then(pickArea), { className: 'h2-btn' }) : null,
        h('div', { className: 'goto-row' }, h('span', { textContent: t('zoom') }), btn('−', () => setZoom(zoom / 1.25), { className: 'h2-btn', 'aria-label': t('zoomOut') }),
            btn('+', () => setZoom(zoom * 1.25), { className: 'h2-btn', 'aria-label': t('zoomIn') })),
        h('div', { className: 'goto-row', role: 'group', 'aria-label': t('paper') }, ...['light', 'warm', 'dark'].map((n) => btn(t(n), () => paper(n), { className: 'h2-btn' })))].filter(Boolean));
    window.MnfzShell.openLayer(go);
}

/* ── One tap hides every assistant mark ── */
function setAssistants(hidden) {
    assistantsHidden = hidden;
    try { localStorage.setItem('mnfz-assist-hidden', hidden ? '1' : ''); } catch (_) {}
    closeSheet();
    repaint();
    groupToggle();
}
function groupToggle() {
    const stack = document.getElementById('lyStackList');
    if (!stack) return;
    document.getElementById('assistToggle')?.remove();
    const box = h('input', { type: 'checkbox', checked: !assistantsHidden, on: { change: () => setAssistants(!box.checked) } });
    stack.before(h('label', { className: 'cn-check', id: 'assistToggle' }, box, h('span', { textContent: t('assistLayer') })));
}
const baseLayers = window.renderLayersDrawer;
window.renderLayersDrawer = function () { baseLayers.apply(this, arguments); groupToggle(); };

/* ── A rectangle the reader draws: one assistant may mark exactly that, once ── */
async function pickArea() {
    const res = await fetch('/user/connections', { credentials: 'same-origin' });
    const list = res.ok ? (await res.json()).connections.filter((c) => c.scopes.includes('annotations:suggest')) : [];
    const panel = h('div', { className: 'reconnect-hint area-panel', role: 'status' });
    const cancel = () => { panel.remove(); document.querySelector('.area-catch')?.remove(); };
    document.querySelector('.area-panel')?.remove();
    document.body.append(panel);
    if (!list.length) { panel.append(h('span', { textContent: t('areaNone') }), btn(t('close'), cancel, { className: 'h2-btn' })); return; }
    const who = h('select', { className: 'cn-field', 'aria-label': t('areaWhich') }, ...list.map((c) => h('option', { value: c.id, textContent: c.label })));
    const text = h('span', { textContent: t('areaPick') });
    panel.append(text, who, btn(t('cancel'), cancel, { className: 'h2-btn' }));
    const page = position().page;
    renderPageInto(page).then(() => {
        const wrap = pageDOM[page].wrap;
        const catcher = h('div', { className: 'area-catch' });
        const frame = h('i');
        catcher.append(frame);
        wrap.append(catcher);
        let from = null, box = null;
        const at = (e) => { const r = catcher.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (e.clientY - r.top) / r.height))]; };
        catcher.addEventListener('pointerdown', (e) => { catcher.setPointerCapture(e.pointerId); from = at(e); });
        catcher.addEventListener('pointermove', (e) => {
            if (!from) return;
            const to = at(e);
            box = [Math.min(from[0], to[0]), Math.min(from[1], to[1]), Math.abs(to[0] - from[0]), Math.abs(to[1] - from[1])].map((v) => Math.round(v * 1e6) / 1e6);
            Object.assign(frame.style, { left: box[0] * 100 + '%', top: box[1] * 100 + '%', width: box[2] * 100 + '%', height: box[3] * 100 + '%' });
        });
        catcher.addEventListener('pointerup', async () => {
            from = null;
            if (!box) return;
            const reply = await fetch('/user/selections', { method: 'POST', credentials: 'same-origin', headers: _workspaceHeaders(),
                body: JSON.stringify({ grant_id: who.value, doc_id: serverPdfDocId || currentDocId, page, bbox: box }) });
            if (!reply.ok) { text.textContent = t('areaBad'); return; }
            const data = await reply.json();
            catcher.remove();
            const code = h('input', { className: 'cn-field', readOnly: true, dir: 'ltr', 'aria-label': t('areaReady'),
                value: JSON.stringify({ selection_id: data.selection_id, page, page_fp: data.page_fp }) });
            text.textContent = t('areaReady');
            who.replaceWith(code);
            code.select();
        });
    });
}

/* ── Wiring ── */
const navButton = h('button', { type: 'button', className: 'menu-btn', id: 'readerNavBtn', 'aria-haspopup': 'dialog',
    innerHTML: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true"><path d="M6 3h9l4 4v14H6zM9 12h7M9 16h7M9 8h3"/></svg>',
    on: { click: openGoTo } });
document.querySelector('.sp-top-right').prepend(navButton);
const label = () => { navButton.setAttribute('aria-label', t('go')); navButton.title = t('go'); };
label();
/* The player's "Page" label opens long-document navigation, within thumb reach. */
const dock = document.getElementById('npPageLbl');
dock?.addEventListener('click', openGoTo);
const baseLang = window.applyAppLang;
window.applyAppLang = function () { baseLang.apply(this, arguments); label(); sheet?.remove(); sheet = null; sheetId = ''; queueLayout(); };
if (localStorage.getItem('mnfz-paper') === 'warm' && document.documentElement.getAttribute('data-theme') !== 'dark') document.documentElement.setAttribute('data-paper', 'warm');

const baseBuild = window.buildPageContainers;
window.buildPageContainers = function () {
    asked = 0; asking.clear(); history_ = []; zoom = 1; openGroup = ''; closeSheet(); layer.replaceChildren(); leaders.replaceChildren(); cache.clear();
    baseBuild();
    queueLayout();
};
const baseRender = window.renderPageInto;
const baseFlush = window.flushVisiblePageQueue;
window.flushVisiblePageQueue = function () { pumping = true; try { baseFlush(); } finally { pumping = false; } };
async function render(n) {
    const fresh = pageDOM[n] && !pageDOM[n].rendered;
    if (fresh) prune();                  // free what was scrolled past before decoding the next page
    await baseRender(n);
    if (fresh && pageDOM[n] && pageDOM[n].rendered) { paintStickyHighlightsOnPage(n); prune(); queueLayout(false); }
}
window.renderPageInto = async function (n) {
    const pd = pageDOM[n];
    if (pumping || !pd) return render(n);
    asked = n;                           // the caller needs the words of this page when this returns
    asking.add(n);
    try {
        for (let i = 0; pd.inFlight && pageDOM[n] === pd && i < 250; i++) await new Promise((done) => setTimeout(done, 40));
        await render(n);
    } finally { asking.delete(n); }
};
let timer;
viewer.addEventListener('scroll', () => { clearTimeout(timer); timer = setTimeout(() => { asked = 0; prune(); queueLayout(); }, 150); }, { passive: true });
new MutationObserver(() => { if (!document.body.classList.contains('reader-active')) { closeSheet(); layer.remove(); leaders.remove(); hint?.remove(); reconnect = ''; } else queueLayout(); })
    .observe(document.body, { attributes: true, attributeFilter: ['class'] });
window.addEventListener('mnfz:account', () => { closeSheet(); layer.replaceChildren(); leaders.replaceChildren(); cache.clear(); });

document.getElementById('librarySearchInput')?.addEventListener('keydown', (e) => { if (e.key === 'Escape') document.body.classList.remove('show-find'); });
document.getElementById('librarySearchInput')?.addEventListener('blur', (e) => { if (!e.target.value) setTimeout(() => document.body.classList.remove('show-find'), 200); });

document.addEventListener('keydown', (e) => {
    if (e.key.toLowerCase() !== 'g' || e.ctrlKey || e.metaKey || e.altKey || !document.body.classList.contains('reader-active')) return;
    if (e.target.closest && e.target.closest('input,textarea,select,[contenteditable],[role="dialog"]')) return;
    e.preventDefault();
    openGoTo();
});

const baseAddNote = window.addQuickStickyNote;
window.addQuickStickyNote = function () {
    const before = stickyNotes.length;
    baseAddNote();
    const note = stickyNotes.length > before && stickyNotes[0];
    // A note belongs to words: ask for them now. Cancel keeps it as an unplaced draft.
    if (note && !Number.isInteger(note.startIdx)) setTimeout(() => startReconnect(note.id), 150);
};

/* Zoom so that the point under the fingers stays under them. */
function zoomAt(value, x, y) {
    const hit = document.elementFromPoint(x, y)?.closest('.page-wrap');
    if (!hit) return setZoom(value);
    const page = Number(hit.dataset.page), before = hit.getBoundingClientRect();
    const fx = (x - before.left) / before.width, fy = (y - before.top) / before.height;
    setZoom(value);
    const wrap = pageDOM[page].wrap, view = viewer.getBoundingClientRect();
    // Absolute target: smooth scrolling would make any relative adjustment read a stale position.
    viewer.scrollTo({ top: wrap.offsetTop + fy * wrap.offsetHeight - (y - view.top),
        left: wrap.offsetLeft + fx * wrap.offsetWidth - (x - view.left), behavior: 'instant' });
}
/* A note made from a selection: its words come with it. */
function noteFor(page, start, end, quote, extra) {
    const placed = Number.isInteger(start);
    const note = { id: 'sn_' + Date.now() + '_' + Math.random().toString(36).slice(2, 6), page, startIdx: placed ? start : null, endIdx: placed ? end : null,
        quote: (quote || '').slice(0, 600), text: '', tag: '', layerId: 'highlights', ts: Date.now(), ...extra };
    stickyNotes.unshift(note);
    saveStickyNotes();
    paintStickyHighlightsOnPage(page);
    relayout();
    setTimeout(() => (placed ? jump(note.id, !note.text) : startReconnect(note.id)), 80);
    return note;
}

/* The same without moving the reader: the words are marked where they are. */
function mark(page, start, end, quote, text) {
    const note = { id: 'sn_' + Date.now() + '_' + Math.random().toString(36).slice(2, 6), page, startIdx: start, endIdx: end,
        quote: quote.slice(0, 600), text, tag: '', layerId: 'highlights', ts: Date.now() };
    ensureLayerVisible('highlights');
    stickyNotes.unshift(note);
    saveStickyNotes();
    relayout();
    repaint();
    return note;
}
function write(id, text) {
    const note = stickyNotes.find((n) => n.id === id);
    if (!note) return;
    note.text = text;
    note.ts = Date.now();
    cache.delete(id);
    saveStickyNotes();
    repaint();
}
function putAt(page, frac) { restore({ page, frac }); pinVisiblePage(page); }

/* Answers an assistant wrote under one of the reader's notes, unless assistant notes are switched off. */
const answersFor = (n) => (assistantsHidden || !window.MnfzAnswers ? [] : window.MnfzAnswers.answersTo(n));

window.MnfzReader = { h, btn, isAssistant, answersFor, mark, write, putAt, position, prune, show, waiting, review, shown: () => visibleNotes(true), zoomAt, noteFor, relayout, claim, jump, goPage, setZoom, step, openSheet, closeSheet, paper,
    stats: () => ({ rendered: Object.values(pageDOM).filter((p) => p.rendered).length, words: viewer.querySelectorAll('.word-box').length,
        cards: layer.children.length, zoom, back: history_.length }) };
}());
