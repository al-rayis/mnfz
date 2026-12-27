/* Mnfz reading: Page or Text, sentence actions, listening focus, one suggestion at a time, Continue on Home. */
(function () {
'use strict';
const R = window.MnfzReader;
if (!R) return;
const STR = {
    en: { view: 'Reading view', page: 'Page', text: 'Text', textLabel: 'Book text', comfort: 'Reading comfort', size: 'Text size', space: 'Line spacing', paper: 'Paper',
        light: 'Light', warm: 'Warm paper', dark: 'Dark', dim: 'Dim other sentences while listening', textOnly: 'Size and spacing apply to Text view.', close: 'Close',
        actions: 'Sentence', listen: 'Listen', mark: 'Highlight', unmark: 'Remove highlight', note: 'Note', ask: 'Ask', write: 'Write a note', save: 'Save note', saveCopy: 'Save as my note',
        marked: 'Highlighted', noted: 'Note added', undo: 'Undo', openNote: 'Open note', askText: 'Help me understand this sentence: “{q}”',
        image: 'This page is an image, so it has no text to show.', openPage: 'Open it in Page view', pageN: 'Page {p}', done: 'Done', drawing: 'Drawing', marking: 'Highlighting words',
        one: '1 suggestion', two: '2 suggestions', many: '{n} suggestions', few: '{n} suggestions', review: 'Suggestion {n} of {t}', by: 'From {a}', keep: 'Keep', edit: 'Edit', dismiss: 'Dismiss', next: 'Next suggestion',
        kept: 'Kept', dismissed: 'Dismissed', saved: 'Saved as your note', failed: 'That did not save. Try again.', cont: 'Continue', resume: 'Continue reading', of: 'Page {p} of {t}', stopped: 'You stopped here:' },
    ar: { view: 'طريقة العرض', page: 'صفحة', text: 'نص', textLabel: 'نص الكتاب', comfort: 'راحة القراءة', size: 'حجم النص', space: 'تباعد الأسطر', paper: 'الورق',
        light: 'فاتح', warm: 'ورق دافئ', dark: 'داكن', dim: 'تخفيت بقية الجمل أثناء الاستماع', textOnly: 'الحجم والتباعد يخصان عرض النص.', close: 'إغلاق',
        actions: 'الجملة', listen: 'استمع', mark: 'تظليل', unmark: 'إزالة التظليل', note: 'ملاحظة', ask: 'اسأل', write: 'اكتب ملاحظة', save: 'حفظ الملاحظة', saveCopy: 'حفظ كملاحظة لي',
        marked: 'تم التظليل', noted: 'أضيفت الملاحظة', undo: 'تراجع', openNote: 'فتح الملاحظة', askText: 'ساعدني على فهم هذه الجملة: «{q}»',
        image: 'هذه الصفحة صورة، فلا نص فيها للعرض.', openPage: 'افتحها في عرض الصفحة', pageN: 'صفحة {p}', done: 'تم', drawing: 'الرسم', marking: 'تظليل الكلمات',
        one: 'اقتراح واحد', two: 'اقتراحان', few: '{n} اقتراحات', many: '{n} اقتراحًا', review: 'اقتراح {n} من {t}', by: 'من {a}', keep: 'احتفاظ', edit: 'تعديل', dismiss: 'تجاهل', next: 'الاقتراح التالي',
        kept: 'تم الاحتفاظ به', dismissed: 'تم التجاهل', saved: 'حُفظت كملاحظة لك', failed: 'لم يتم الحفظ. حاول مرة أخرى.', cont: 'متابعة', resume: 'متابعة القراءة', of: 'صفحة {p} من {t}', stopped: 'توقفت هنا:' },
};
const t = (k, v) => STR[document.documentElement.lang === 'ar' ? 'ar' : 'en'][k].replace(/\{(\w)\}/g, (_, n) => v[n]);
const el = (tag, props = {}, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
        if (k === 'on') for (const [e, fn] of Object.entries(v)) node.addEventListener(e, fn);
        else if (k in node) node[k] = v;
        else node.setAttribute(k, v);
    }
    node.append(...kids.filter(Boolean));
    return node;
};
const btn = (label, run, cls = 'h2-btn', props = {}) => el('button', { type: 'button', className: cls, textContent: label, on: { click: run }, ...props });
const closer = (run) => el('button', { type: 'button', className: 'h2-icon', innerHTML: window.MnfzShell.icon('close'), 'aria-label': t('close'), on: { click: run } });
const pref = (k, d) => { try { return localStorage.getItem('mnfz-' + k) ?? d; } catch (_) { return d; } };
const keep = (k, v) => { try { localStorage.setItem('mnfz-' + k, v); } catch (_) {} };
const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches || document.body.classList.contains('reduce-motion');
const reading = () => document.body.classList.contains('reader-active') && pdfPages.length > 0;
const wordsOf = (page) => (pdfPages[page - 1] && pdfPages[page - 1].words) || [];

/* ── Paragraphs and sentences, from the same words the page and the voice use ── */
function paragraphs(words) {
    const out = [], gaps = [];
    let cur = null, last = null;
    for (const w of words) {                     // the usual distance between lines on this page
        if (w.skip) continue;
        if (last && w.y0 > last.y0 + (last.y1 - last.y0) * 0.6) gaps.push(w.y0 - last.y1);
        last = w;
    }
    gaps.sort((a, b) => a - b);
    const line = gaps.length ? gaps[gaps.length >> 1] : 0;
    last = null;
    words.forEach((w, i) => {
        if (w.skip) return;
        const size = w.y1 - w.y0;
        let joined = cur && w.block === last.block;
        if (cur && !joined) {                    // some files give every line its own block
            const before = last.y1 - last.y0, gap = w.y0 - last.y1;
            joined = !isSentenceEnd(last.text) && Math.abs(size - before) < before * 0.12 && gap > -before * 0.5
                && gap < Math.min(before * 1.6, Math.max(before * 0.5, line * 1.25));
        }
        if (!joined) out.push(cur = []);
        cur.push(i);
        last = w;
    });
    return out.map((ids) => closingMarks(words, ids));
}
/* Some Arabic files store the full stop that ends a line before its first word. Read it where the eye sees it. */
function closingMarks(words, ids) {
    const out = [];
    for (let at = 0; at < ids.length;) {
        const first = words[ids[at]];
        let end = at + 1;
        while (end < ids.length && Math.abs(words[ids[end]].y0 - first.y0) < (first.y1 - first.y0) * 0.5) end++;
        const line = ids.slice(at, end);
        if (line.length > 1 && /^[.!؟?،؛:]+$/.test(first.text) && /[\u0600-\u06FF]/.test(words[line[1]].text) && first.x1 <= words[line[1]].x0) line.push(line.shift());
        out.push(...line);
        at = end;
    }
    return out;
}
const endsSentence = (text) => !NOT_SENTENCE_END.test(text) && /[.!؟?۔]$/.test(text.replace(TRAILING_CLOSERS, ''));
function sentences(words) {
    const out = [];
    paragraphs(words).forEach((ids, para) => {
        let from = 0;
        ids.forEach((i, at) => {
            if (!endsSentence(words[i].text) && at < ids.length - 1) return;
            const own = ids.slice(from, at + 1);
            out.push({ lo: Math.min(...own), hi: Math.max(...own), para, ids: own });
            from = at + 1;
        });
    });
    return out;
}
// The sentence that lights up while listening is the sentence that a tap selects.
window.computeSentences = (words) => sentences(words).map((s) => ({ start: s.lo, end: s.hi }));
const sentenceAt = (page, i) => sentences(wordsOf(page)).find((s) => i >= s.lo && i <= s.hi);
const speakIndex = (page, i) => wordsOf(page).slice(0, i).filter((w) => !w.skip).length;
const quoteOf = (page, lo, hi) => wordsOf(page).slice(lo, hi + 1).map((w) => w.text).join(' ').trim();      // stored order: what a note is matched on
/* No space before closing or after opening marks. */
const gap = (before, word) => !!before && !/^[،؛؟!,.:)\]}»…٪%]/.test(word) && !/[([{«]$/.test(before);
/* The same words in the order they are read, for showing to people. */
function proseOf(page, lo, hi) {
    const words = wordsOf(page), s = sentenceAt(page, lo), ids = s && s.lo === lo && s.hi === hi ? s.ids : null;
    if (!ids) return quoteOf(page, lo, hi);
    let out = '', before = '';
    for (const i of ids) { out += (gap(before, words[i].text) ? ' ' : '') + words[i].text; before = words[i].text; }
    return out;
}

/* ── One panel above the player: sentence actions, a note, or a suggestion ── */
const panel = el('section', { id: 'readingPanel', className: 'rd-panel', hidden: true, role: 'region' });
const toast = el('div', { id: 'readingToast', className: 'rd-toast', hidden: true, role: 'status' });
document.body.append(panel, toast);
let sel = null, reviewing = '', toastEnd = null;
const drafts = new Map();

function say(text, undo) {
    clearTimeout(toastEnd);
    toast.replaceChildren(...[el('span', { textContent: text }), undo && btn(t('undo'), async () => { toast.hidden = true; await undo(); })].filter(Boolean));
    toast.hidden = false;
    toastEnd = setTimeout(() => { toast.hidden = true; }, 7000);
}
function fill(label, ...kids) {
    panel.setAttribute('aria-label', label);
    panel.replaceChildren(...kids.filter(Boolean));
    panel.hidden = false;
    paintSelection();
    uncover();
    count();
}
function closePanel() {
    if (panel.hidden) return;
    sel = null;
    reviewing = '';
    panel.hidden = true;
    paintSelection();
    count();
}
const target = () => sel || (reviewing && R.waiting().find((n) => n.id === reviewing) && (() => { const n = R.waiting().find((x) => x.id === reviewing); return { page: n.page, lo: n.startIdx, hi: n.endIdx }; })()) || null;
const boxOf = (page, i) => (text.on ? text.word(page, i) : pageDOM[page] && pageDOM[page].wordBoxes && pageDOM[page].wordBoxes[i]) || null;
function paintSelection() {
    document.querySelectorAll('.sent-on').forEach((b) => b.classList.remove('sent-on'));
    const at = target();
    if (!at || !Number.isInteger(at.lo)) return;
    for (let i = at.lo; i <= at.hi; i++) boxOf(at.page, i)?.classList.add('sent-on');
}
/* The panel never sits on the words it is about. */
function uncover() {
    const at = target();
    const last = at && Number.isInteger(at.hi) && boxOf(at.page, at.hi), first = at && Number.isInteger(at.lo) && boxOf(at.page, at.lo);
    if (!last || !first) return;
    const view = text.on ? text.node : viewer;
    const room = panel.getBoundingClientRect().top - 16, top = view.getBoundingClientRect().top + 16;
    const over = last.getBoundingClientRect().bottom - room, spare = first.getBoundingClientRect().top - top;
    if (over > 0) view.scrollBy({ top: Math.min(over, Math.max(0, spare)), behavior: calm() ? 'instant' : 'smooth' });
    else if (spare < 0) view.scrollBy({ top: spare, behavior: calm() ? 'instant' : 'smooth' });
}

/* ── Sentence actions ── */
const mine = (s) => stickyNotes.find((n) => n.origin !== 'assistant' && n.page === s.page && n.startIdx === s.lo && n.endIdx === s.hi);
function select(page, index) {
    const theirs = R.waiting().find((n) => n.page === page && Number.isInteger(n.startIdx) && index >= n.startIdx && index <= n.endIdx);
    if (theirs) { review(theirs.id); return; }
    const s = sentenceAt(page, index);
    if (!s) return;
    if (sel && sel.page === page && sel.lo === s.lo && !panel.hidden) { closePanel(); return; }
    reviewing = '';
    sel = { page, lo: s.lo, hi: s.hi };
    actions();
}
function actions() {
    const s = sel, quote = quoteOf(s.page, s.lo, s.hi), prose = proseOf(s.page, s.lo, s.hi), note = mine(s);
    const plain = note && !note.text;
    fill(t('actions'),
        el('div', { className: 'rd-head' }, el('p', { className: 'rd-quote', dir: 'auto', textContent: prose }), closer(closePanel)),
        el('div', { className: 'rd-acts' },
            btn(t('listen'), () => { closePanel(); playFromWord(s.page, speakIndex(s.page, s.lo)); }, 'h2-btn primary'),
            btn(t(plain ? 'unmark' : 'mark'), () => {
                closePanel();
                if (plain) { remove(note.id); return; }
                const made = R.mark(s.page, s.lo, s.hi, quote, '');
                say(t('marked'), () => remove(made.id));
            }, 'h2-btn', { disabled: !!(note && note.text) }),
            btn(t(note && note.text ? 'openNote' : 'note'), write),
            btn(t('ask'), () => {
                closePanel();
                toggleStudyBuddy(true);
                submitStudyBuddyMessage(t('askText', { q: prose.slice(0, 400) }), 'socratic');
            })));
}
function remove(id) {
    deleteStickyNote(id);
    const old = document.getElementById('stickyUndoToast');      // our own message is already on screen
    if (old) old.style.display = 'none';
}
function write() {
    const s = sel, key = `${currentDocId}:${s.page}:${s.lo}`, quote = quoteOf(s.page, s.lo, s.hi), note = mine(s);
    const field = el('textarea', { className: 'rd-field', rows: 3, dir: 'auto', value: drafts.get(key) ?? (note ? note.text : ''), 'aria-label': t('write'), placeholder: t('write'),
        on: { input: () => drafts.set(key, field.value) } });       // closing by accident keeps the draft
    fill(t('note'),
        el('div', { className: 'rd-head' }, el('p', { className: 'rd-quote', dir: 'auto', textContent: proseOf(s.page, s.lo, s.hi) }), closer(closePanel)), field,
        el('div', { className: 'rd-acts two' }, btn(t('save'), () => {
            const value = field.value.trim();
            if (!value) { field.focus(); return; }
            drafts.delete(key);
            closePanel();
            if (note) {
                const live = stickyNotes.find((n) => n.id === note.id) || note, before = live.text;
                R.write(live.id, value);
                say(t('noted'), () => R.write(live.id, before));
            } else {
                const made = R.mark(s.page, s.lo, s.hi, quote, value);
                say(t('noted'), () => remove(made.id));
            }
        }, 'h2-btn primary')), ...(note && R.answersFor(note).length ? window.MnfzAnswers.preview(note) : []));
    panel.querySelectorAll('.an-open').forEach((b) => b.addEventListener('click', closePanel));      // the full answer opens in its own sheet
    field.focus({ preventScroll: true });
}

/* ── Suggestions, one at a time ── */
const chip = el('button', { type: 'button', id: 'suggestChip', className: 'rd-chip', hidden: true, on: { click: () => review() } });
document.body.append(chip);              // not inside the player, which changes shape when touched
const amount = (n) => t(n === 1 ? 'one' : n === 2 ? 'two' : n <= 10 ? 'few' : 'many', { n });
function count() {
    const n = reading() && panel.hidden ? R.waiting().length : 0;
    chip.hidden = !n;
    if (n) { chip.textContent = document.documentElement.clientWidth < 480 ? `✦ ${n}` : amount(n); chip.setAttribute('aria-label', amount(n)); }
}
function review(id) {
    const all = R.waiting();
    const note = all.find((n) => n.id === id) || all[0];
    if (!note) { closePanel(); return; }
    sel = null;
    reviewing = note.id;
    if (text.on && Number.isInteger(note.startIdx)) text.go(note.page, note.startIdx);
    else { if (text.on) setView('page'); R.show(note); }
    const said = note.text || note.reason || '';
    const at = all.indexOf(note);
    const row = el('div', { className: 'rd-acts three' },
        btn(t('keep'), () => decide(note, 'verify'), 'h2-btn primary'),
        btn(t('edit'), () => {
            const field = el('textarea', { className: 'rd-field', rows: 3, dir: 'auto', value: said, 'aria-label': t('edit') });
            row.replaceWith(field, el('div', { className: 'rd-acts two' }, btn(t('saveCopy'), () => { if (field.value.trim()) decide(note, 'edit', field.value.trim()); }, 'h2-btn primary')));
            panel.querySelector('.rd-said')?.remove();
            field.focus({ preventScroll: true });
            uncover();
        }),
        btn(t('dismiss'), () => decide(note, 'dismiss')));
    fill(t('review', { n: at + 1, t: all.length }),
        el('div', { className: 'rd-head' }, el('div', {}, el('strong', { textContent: t('review', { n: at + 1, t: all.length }) }), el('span', { className: 'rd-by', dir: 'auto', textContent: t('by', { a: note.author || '' }) })),
            all.length > 1 ? btn('›', () => review(all[(at + 1) % all.length].id), 'h2-icon rd-next', { 'aria-label': t('next') }) : null, closer(closePanel)),
        note.quote ? el('p', { className: 'rd-quote', dir: 'auto', textContent: note.quote }) : null,
        said ? el('p', { className: 'rd-said', dir: 'auto', textContent: said }) : null, row);
    setTimeout(() => { paintSelection(); uncover(); }, 350);         // the page may still be loading its words
}
async function decide(note, action, words) {
    panel.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    const done = await R.review(note, action, words);
    if (!done) { review(note.id); say(t('failed')); return; }
    say(t({ verify: 'kept', edit: 'saved', dismiss: 'dismissed' }[action]), async () => {
        if (done.copy_id) remove(done.copy_id);
        if (!stickyNotes.some((n) => n.id === note.id)) stickyNotes.push(note);
        const live = stickyNotes.find((n) => n.id === note.id);
        if (await R.review(live, 'restore')) review(live.id); else say(t('failed'));
    });
    count();
    if (R.waiting().length) review(R.waiting()[0].id); else closePanel();
}

/* ── Listening focus: a veil over the page with the spoken sentence left clear. The PDF itself is untouched. ── */
let veilKey = '';
function lift() {
    veilKey = '';
    document.body.classList.remove('listen-focus');
    document.querySelectorAll('.page-wrap.speaking').forEach((w) => w.classList.remove('speaking'));
    document.querySelectorAll('.page-wrap > .rd-veil').forEach((v) => v.remove());
}
function veil(index) {
    const range = sentenceRanges.find((r) => index >= r.start && index <= r.end);
    const pd = pageDOM[currentPage], data = pdfPages[currentPage - 1];
    if (pref('listen-focus', '1') !== '1' || !range || !pd || !data || !isPlaying || text.on) { if (veilKey) lift(); return; }
    const key = `${currentPage}:${range.start}`;
    if (key === veilKey && pd.wrap.querySelector('.rd-veil')) return;
    lift();
    veilKey = key;
    const lines = [];
    for (let i = range.start; i <= range.end; i++) {
        const w = data.words[speakMap[i]], line = lines[lines.length - 1];
        if (!w) continue;
        if (line && Math.abs((w.y0 + w.y1) / 2 - (line[1] + line[3]) / 2) < (w.y1 - w.y0) * 0.6) {
            line[0] = Math.min(line[0], w.x0); line[1] = Math.min(line[1], w.y0); line[2] = Math.max(line[2], w.x1); line[3] = Math.max(line[3], w.y1);
        } else lines.push([w.x0, w.y0, w.x1, w.y1]);
    }
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    const add = (parent, tag, attrs) => { const n = document.createElementNS(ns, tag); Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v)); parent.append(n); return n; };
    svg.setAttribute('class', 'rd-veil');
    svg.setAttribute('viewBox', `0 0 ${data.width} ${data.height}`);
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.setAttribute('aria-hidden', 'true');
    const mask = add(svg, 'mask', { id: 'rdVeil', maskUnits: 'userSpaceOnUse', x: 0, y: 0, width: data.width, height: data.height });
    add(mask, 'rect', { width: data.width, height: data.height, fill: '#fff' });
    for (const [x0, y0, x1, y1] of lines) add(mask, 'rect', { x: x0 - 3, y: y0 - 2, width: x1 - x0 + 6, height: y1 - y0 + 4, rx: 2, fill: '#000' });
    add(svg, 'rect', { width: data.width, height: data.height, mask: 'url(#rdVeil)', class: 'rd-veil-fill' });
    pd.wrap.append(svg);
    pd.wrap.classList.add('speaking');
    document.body.classList.add('listen-focus');
}
const quiet = () => setTimeout(() => { if (!isPlaying || player.paused) { lift(); text.quiet(); } }, 450);     // sentences change over a short pause
onPlayer('pause', quiet);
onPlayer('ended', quiet);
const baseHighlight = window.applyHighlight;
window.applyHighlight = function (index) { baseHighlight(index); veil(index); if (text.on) text.speak(currentPage, speakMap[index]); };

/* ── Text view: the same words, reflowed. Only the pages around the reader exist in the document. ── */
const text = (() => {
    const node = el('div', { id: 'textView', hidden: true, role: 'region', tabIndex: -1 });
    const column = el('div', { className: 'tv-col' });
    node.append(column);
    viewer.after(node);
    const parts = [];                    // parts[page] = section
    let on = false, here = 0, touched = 0, busy = false;

    const fit = () => {
        const r = viewer.getBoundingClientRect();
        Object.assign(node.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' });
    };
    const guess = (page) => {
        const perLine = Math.max(4, Math.min(node.clientWidth || 360, 680) / (size() * 3));
        return Math.round(wordsOf(page).length / perLine * size() * space() + 90);
    };
    const size = () => Number(pref('text-size', '20'));
    const space = () => Number(pref('text-space', '1.7'));
    function style() { column.style.setProperty('--tv-size', size() + 'px'); column.style.setProperty('--tv-space', space()); }

    function build(page) {
        const words = wordsOf(page), kids = [el('div', { className: 'tv-page', textContent: t('pageN', { p: page }) })];
        const groups = paragraphs(words);
        if (!groups.length) {
            kids.push(el('p', { className: 'tv-empty', textContent: t('image') }), btn(t('openPage'), () => setView('page')));
            return kids;
        }
        const heights = groups.flat().map((i) => words[i].y1 - words[i].y0).sort((a, b) => a - b), usual = heights[heights.length >> 1];
        const list = sentences(words);
        let first = true;
        groups.forEach((ids, para) => {
            const heading = ids.length <= 18 && (words[ids[0]].y1 - words[ids[0]].y0) > usual * 1.18;
            const box = el(heading ? 'h3' : 'p', { dir: 'auto' });
            for (const s of list.filter((x) => x.para === para)) {
                const span = el('span', { className: 's', role: 'button', tabIndex: first ? 0 : -1, 'data-lo': s.lo });
                first = false;
                let before = '';
                for (const i of s.ids) {
                    const word = words[i].text;
                    if (gap(before, word)) span.append(' ');
                    span.append(el('span', { className: 'w', 'data-w': i, textContent: word }));
                    before = word;
                }
                box.append(span, ' ');
            }
            kids.push(box);
        });
        return kids;
    }
    /* Pages above the reader change height as they fill or empty; keep the words under the eye where they are. */
    function swap(page, kids) {
        const part = parts[page], before = part.offsetHeight, above = part.offsetTop + before <= node.scrollTop + 1;
        part.classList.toggle('full', !!kids);
        part.style.minHeight = kids ? '' : before + 'px';
        part.replaceChildren(...(kids || []));
        if (above) node.scrollTop += part.offsetHeight - before;
    }
    function ensure(page) { if (parts[page] && !parts[page].classList.contains('full')) { swap(page, build(page)); paint(page); } }
    function pageAt(y) {
        let lo = 1, hi = parts.length - 1;
        while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (parts[mid].offsetTop <= y) lo = mid; else hi = mid - 1; }
        return lo;
    }
    function update() {
        if (!on || busy) return;
        busy = true;
        for (let pass = 0; pass < 3; pass++) {
            const at = pageAt(node.scrollTop + 90);
            for (const n of [at, at - 1, at + 1, at + 2]) ensure(n);
            if (pageAt(node.scrollTop + 90) === at) break;
        }
        const at = pageAt(node.scrollTop + 90);
        for (let n = 1; n < parts.length; n++) if (parts[n].classList.contains('full') && Math.abs(n - at) > 5) swap(n, null);
        if (at !== here) { here = at; R.putAt(at, 0); }
        busy = false;
    }
    const word = (page, i) => parts[page]?.querySelector(`[data-w="${i}"]`) || null;
    function go(page, index) {
        if (!on) return;
        page = Math.max(1, Math.min(parts.length - 1, page));
        [page - 1, page, page + 1].forEach(ensure);
        const spot = Number.isInteger(index) && word(page, index);
        node.scrollTop = spot ? spot.getBoundingClientRect().top - node.getBoundingClientRect().top + node.scrollTop - node.clientHeight * 0.25 : parts[page].offsetTop - 8;
        update();
    }
    /* First word on screen, so that switching views stays on the same line. */
    function where() {
        const top = node.getBoundingClientRect().top + 60, page = pageAt(node.scrollTop + 90);
        for (const n of [page, page + 1]) for (const w of parts[n]?.querySelectorAll('.w') || []) if (w.getBoundingClientRect().bottom > top) return { page: n, index: Number(w.dataset.w) };
        return { page, index: null };
    }
    function paint(only) {
        for (let n = 1; n < parts.length; n++) {
            if (!parts[n].classList.contains('full') || (only && only !== n)) continue;
            parts[n].querySelectorAll('.mark,.assist').forEach((w) => w.classList.remove('mark', 'assist'));
            parts[n].querySelectorAll('.tv-note').forEach((b) => b.remove());
            for (const note of R.shown()) {
                if (note.page !== n || !Number.isInteger(note.startIdx)) continue;
                for (let i = note.startIdx; i <= note.endIdx; i++) word(n, i)?.classList.add(note.origin === 'assistant' ? 'assist' : 'mark');
                if (note.origin !== 'assistant' && (note.text || R.answersFor(note).length)) {
                    word(n, note.endIdx)?.closest('.s')?.after(btn('', () => { sel = { page: n, lo: note.startIdx, hi: note.endIdx }; reviewing = ''; write(); }, 'tv-note', { 'aria-label': `${t('openNote')}: ${(note.text || note.quote || '').slice(0, 80)}` }));
                }
            }
        }
        paintSelection();
    }
    function speak(page, index) {
        ensure(page);
        const at = word(page, index);
        node.querySelectorAll('.w.on').forEach((w) => w.classList.remove('on'));
        if (!at) return;
        at.classList.add('on');
        const line = at.closest('.s');
        if (!line.classList.contains('now')) { node.querySelectorAll('.s.now').forEach((x) => x.classList.remove('now')); line.classList.add('now'); }
        node.classList.toggle('listening', pref('listen-focus', '1') === '1' && isPlaying);
        if (Date.now() - touched < 4000) return;         // the reader is looking elsewhere: do not pull them back
        const r = at.getBoundingClientRect(), v = node.getBoundingClientRect();
        if (r.top < v.top + 70 || r.bottom > v.bottom - 150) node.scrollBy({ top: r.top - v.top - v.height * 0.33, behavior: calm() ? 'instant' : 'smooth' });
    }
    function quietNow() {
        node.classList.remove('listening');
        if (!isPlaying) node.querySelectorAll('.w.on,.s.now').forEach((x) => x.classList.remove('on', 'now'));
    }
    function open(page, index) {
        on = true;
        here = 0;
        document.body.classList.add('text-view');
        node.hidden = false;
        node.setAttribute('aria-label', t('textLabel'));
        fit();
        style();
        parts.length = 1;
        for (let n = 1; n <= pdfPages.length; n++) parts.push(el('section', { 'data-page': n }));
        parts.slice(1).forEach((p, i) => { p.style.minHeight = guess(i + 1) + 'px'; });
        column.replaceChildren(...parts.slice(1));
        go(page, index);
        lift();
        R.prune();                       // page pictures are not needed here, so stop fetching them
    }
    function shut() {
        on = false;
        document.body.classList.remove('text-view');
        node.hidden = true;
        node.classList.remove('listening');
        column.replaceChildren();
        parts.length = 0;
    }
    let frame = 0;
    node.addEventListener('scroll', () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; update(); }); }, { passive: true });
    for (const e of ['wheel', 'touchmove', 'keydown']) node.addEventListener(e, () => { touched = Date.now(); }, { passive: true });
    node.addEventListener('click', (e) => {
        if (!getSelection().isCollapsed) return;         // copying text is not a tap
        const w = e.target.closest('.w'), s = e.target.closest('.s');
        if (w || s) select(Number(e.target.closest('[data-page]').dataset.page), Number(w ? w.dataset.w : s.dataset.lo));
    });
    node.addEventListener('keydown', (e) => {
        const s = e.target.closest('.s');
        if (!s) return;
        const step = e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0;
        if (step) {
            const all = [...node.querySelectorAll('.s')], next = all[all.indexOf(s) + step];
            if (next) { s.tabIndex = -1; next.tabIndex = 0; next.focus(); }
        } else if (e.key === 'Enter' || e.key === ' ') select(Number(s.closest('[data-page]').dataset.page), Number(s.dataset.lo));
        else return;
        e.preventDefault();
        e.stopPropagation();
    });
    new ResizeObserver(() => { if (on) { const at = where(); fit(); go(at.page, at.index ?? undefined); } }).observe(viewer);
    return { node, go, word, where, paint, speak, open, shut, style, quiet: quietNow, get on() { return on; },
        restyle() { const at = on && where(); style(); if (at) go(at.page, at.index ?? undefined); },
        stats: () => ({ full: parts.filter((p) => p && p.classList.contains('full')).length, words: node.querySelectorAll('.w').length }) };
})();

function setView(view, silent) {
    if (!silent) keep('reader-view', view);
    if (!reading() || (view === 'text') === text.on) { label(); return; }
    closePanel();
    if (view === 'text') {
        R.closeSheet();
        const pos = R.position(), data = pdfPages[pos.page - 1];
        const index = pos.frac > 0.02 ? data.words.findIndex((w) => !w.skip && w.y0 / data.height >= pos.frac) : -1;
        text.open(pos.page, index >= 0 ? index : undefined);
    } else {
        const at = text.where(), data = pdfPages[at.page - 1], w = data.words[at.index];
        text.shut();
        R.putAt(at.page, w ? Math.max(0, w.y0 / data.height - 0.02) : 0);
        window.flushVisiblePageQueue();
        R.relayout();
    }
    label();
}

/* ── Header: Page or Text, and reading comfort ── */
const switcher = el('div', { id: 'viewSwitch', className: 'rd-switch', role: 'group' }, btn('', () => setView('page'), '', { 'data-view': 'page' }), btn('', () => setView('text'), '', { 'data-view': 'text' }));
const comfort = btn('Aa', openComfort, 'menu-btn', { id: 'comfortBtn', 'aria-haspopup': 'dialog' });
document.getElementById('readerNavBtn').before(switcher, comfort);
function label() {
    switcher.setAttribute('aria-label', t('view'));
    comfort.setAttribute('aria-label', t('comfort'));
    comfort.title = t('comfort');
    comfort.textContent = document.documentElement.lang === 'ar' ? 'أأ' : 'Aa';
    switcher.querySelectorAll('button').forEach((b) => { b.textContent = t(b.dataset.view); b.setAttribute('aria-pressed', String((b.dataset.view === 'text') === text.on)); });
}
let sheet;
function openComfort() {
    if (!sheet) { sheet = el('div', { className: 'h2-sheet', id: 'comfortSheet', hidden: true, role: 'dialog', 'data-sheet': '', 'aria-labelledby': 'comfortTitle' }); document.body.append(sheet); }
    const slide = (name, key, min, max, step, value) => el('label', { className: 'rd-slide' }, el('span', { textContent: t(name) }),
        el('input', { type: 'range', min, max, step, value: pref(key, value), on: { input: (e) => { keep(key, e.target.value); text.restyle(); } } }));
    const look = () => (document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : document.documentElement.getAttribute('data-paper') === 'warm' ? 'warm' : 'light');
    const papers = el('div', { className: 'rd-switch wide', role: 'group', 'aria-label': t('paper') }, ...['light', 'warm', 'dark'].map((name) =>
        btn(t(name), () => { R.paper(name); papers.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.name === name))); }, '', { 'data-name': name, 'aria-pressed': String(look() === name) })));
    sheet.replaceChildren(el('header', {}, el('h2', { id: 'comfortTitle', textContent: t('comfort') }), closer(() => window.MnfzShell.closeLayer())),
        slide('size', 'text-size', 15, 32, 1, '20'), slide('space', 'text-space', 1.4, 2.3, 0.05, '1.7'), el('p', { className: 'cn-help', textContent: t('textOnly') }), papers,
        el('label', { className: 'cn-check' }, el('input', { type: 'checkbox', checked: pref('listen-focus', '1') === '1', on: { change: (e) => { keep('listen-focus', e.target.checked ? '1' : '0'); if (!e.target.checked) { lift(); text.quiet(); } } } }), el('span', { textContent: t('dim') })));
    window.MnfzShell.openLayer(sheet);
}

/* ── A tap on the page selects its sentence. Tools, reconnecting and skipped words keep their own behaviour. ── */
viewer.addEventListener('click', (e) => {
    const box = e.target.closest('.word-box[data-page][data-widx]');
    if (!box) { if (!e.target.closest('.note-card,.note-tab,button,a,textarea')) closePanel(); return; }
    if (penModeActive || _inkState.active || box.classList.contains('skip-word')) return;
    e.stopPropagation();
    select(Number(box.dataset.page), Number(box.dataset.widx));
}, true);
viewer.addEventListener('dblclick', (e) => {             // the quick way: play from this very word
    const box = e.target.closest('.word-box[data-page][data-widx]');
    if (!box || penModeActive || _inkState.active || box.classList.contains('skip-word')) return;
    e.stopPropagation();
    closePanel();
    playFromWord(Number(box.dataset.page), speakIndex(Number(box.dataset.page), Number(box.dataset.widx)));
}, true);
document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || panel.hidden || !document.getElementById('shellScrim').hidden) return;      // an open sheet closes first
    e.preventDefault();
    e.stopPropagation();
    closePanel();
}, true);

/* Drawing and word highlighting start from Go to; this says they are on and ends them. */
const tool = el('div', { id: 'toolDone', className: 'rd-toast', hidden: true, role: 'status' });
document.body.append(tool);
let wasReading = false;
function sync() {
    const body = document.body.classList, active = reading();
    const drawing = body.contains('ink-mode-active'), marking = body.contains('pen-mode-active') && !document.querySelector('.reconnect-hint');
    if ((drawing || body.contains('pen-mode-active')) && text.on) setView('page', true);
    if (drawing || body.contains('pen-mode-active')) closePanel();
    const show = active && (drawing || marking), said = t(drawing ? 'drawing' : 'marking');
    if (tool.hidden === show || (show && tool.dataset.said !== said)) {
        tool.dataset.said = said;
        tool.replaceChildren(el('span', { textContent: said }), btn(t('done'), () => activateRadialTool('center')));
        tool.hidden = !show;
    }
    if (wasReading !== active) setTimeout(count, 0);
    if (wasReading && !active) { closePanel(); lift(); toast.hidden = true; if (text.on) text.shut(); label(); home(); }
    wasReading = active;
}
new MutationObserver(sync).observe(document.body, { attributes: true, attributeFilter: ['class'] });

/* ── Follow the reader: book changes, jumps, language ── */
const wrap = (name, after) => { const base = window[name]; window[name] = function () { const out = base.apply(this, arguments); after.apply(null, arguments); return out; }; };
let moved = false;                       // only a reader who scrolled or listened has a new place worth saving
wrap('buildPageContainers', () => { moved = false; closePanel(); lift(); if (text.on) text.shut(); label(); });
wrap('showReaderView', () => setTimeout(() => {
    if (!reading() || text.on || pref('reader-view', 'page') !== 'text' || penModeActive || _inkState.active) { label(); return; }
    text.open(visiblePage);
    label();
}, 0));
wrap('scrollToPage', (n) => { if (text.on) text.go(n); });
wrap('applyAppLang', () => { closePanel(); label(); count(); home(); if (text.on) { const at = text.where(); text.open(at.page, at.index ?? undefined); } });
window.addEventListener('mnfz:account', () => { closePanel(); toast.hidden = true; drafts.clear(); forget(); home(); });

/* ── Your place: page, sentence and its words, kept on this device ── */
const who = () => String((_authUser && _authUser.id) || 'guest');
function forget() { try { const last = JSON.parse(pref('last-line', 'null')); if (last && last.who !== who()) localStorage.removeItem('mnfz-last-line'); } catch (_) {} }
function place() {
    if (isPlaying && currentHLIdx >= 0) return { page: currentPage, index: speakMap[currentHLIdx] };
    if (text.on) return text.where();
    const pos = R.position(), data = pdfPages[pos.page - 1];
    const index = data.words.findIndex((w) => !w.skip && w.y0 / data.height >= pos.frac);
    return { page: pos.page, index: index < 0 ? null : index };
}
function remember() {
    if (!reading() || !moved || !currentDocId) return;
    const at = place(), s = Number.isInteger(at.index) && sentenceAt(at.page, at.index);
    const word = s ? speakIndex(at.page, s.lo) : 0;
    keep('last-line', JSON.stringify({ who: who(), doc: currentDocId, page: at.page, word, at: Date.now(), text: s ? proseOf(at.page, s.lo, s.hi).slice(0, 220) : '' }));
    if (!isPlaying) scheduleCurrentDocPersist({ progressPage: at.page, progressWordIdx: word, totalPages: pdfPages.length, lastOpened: Date.now() });
}
let later = null;
const soon = () => { clearTimeout(later); later = setTimeout(remember, 900); };
for (const view of [viewer, text.node]) {
    for (const e of ['wheel', 'touchmove']) view.addEventListener(e, () => { moved = true; }, { passive: true });
    view.addEventListener('scroll', soon, { passive: true });
}
document.addEventListener('keydown', () => { if (reading()) moved = true; });
document.addEventListener('pointerdown', (e) => { if (reading() && e.target.closest('#gotoSheet,.sp-player')) moved = true; }, true);
onPlayer('pause', soon);
window.addEventListener('pagehide', remember);

/* ── Home: the last book, below the composer. New readers do not see it. ── */
const box = document.getElementById('homeResume');
function home() {
    if (!box) return;
    let last = null;
    try { last = JSON.parse(pref('last-line', 'null')); } catch (_) {}
    if (last && last.who !== who()) last = null;
    const item = libraryItems.filter((b) => hasSavedProgress(b) || (last && last.doc === b.id)).sort((a, b) => (b.lastOpened || 0) - (a.lastOpened || 0))[0];
    if (item && last && last.doc === item.id && last.at > (item.lastOpened || 0) && last.page !== item.progressPage) {      // the tab closed before the library was written
        Object.assign(item, { progressPage: last.page, progressWordIdx: last.word, lastOpened: last.at });
        putLibraryEntry(item).catch(() => {});
    }
    box.hidden = !item || _standaloneAgentMsgs.length > 0;
    if (box.hidden) { box.replaceChildren(); return; }
    const page = Math.max(1, item.progressPage || 1);
    box.setAttribute('aria-label', t('resume'));
    box.replaceChildren(...[el('h2', { dir: 'auto', textContent: String(item.fileName || '').replace(/\.pdf$/i, '') }),
        el('p', { className: 'rd-where', textContent: item.totalPages ? t('of', { p: page, t: item.totalPages }) : t('pageN', { p: page }) }),
        last && last.doc === item.id && last.text ? el('div', { className: 'rd-last' }, el('span', { textContent: t('stopped') }), el('p', { dir: 'auto', textContent: last.text })) : null,
        el('div', { className: 'h2-actions' }, btn(t('cont'), () => openLibraryItem(item.id, false), 'h2-btn primary'), btn(t('listen'), () => openLibraryItem(item.id, true)))].filter(Boolean));
}
wrap('renderLibraryHome', home);

window.MnfzText = { get on() { return text.on; }, go: (page, index) => text.go(page, index), paint: () => { if (text.on) text.paint(); }, stats: text.stats };
window.MnfzReading = { comfort: openComfort, select, review, count, home, setView, close: closePanel };
label();
home();
}());
