/* Mnfz answers: what an assistant replied under the reader's own notes, and one page that collects it all. */
(function () {
'use strict';
if (!window.MnfzReader) return;           // notes margin switched off: answers show as ordinary suggestions
const { h, btn, review, jump, isAssistant } = window.MnfzReader;
const STR = {
    en: { title: 'Answers to my notes', close: 'Close', by: 'Answer from {a}', kept: 'Kept', keep: 'Keep', dismiss: 'Dismiss', read: 'Read answer', links1: '1 link', links: '{n} links',
        mine: 'Your note', marked: 'You highlighted this', page: 'Page {p}', none: 'No answers yet. Write what you want in any note, such as “YouTube videos for this section”, then ask your assistant to visit this book.',
        waiting0: 'Every note has an answer.', waiting1: '1 note has no answer yet.', waiting: '{n} notes have no answer yet.',
        ask: 'Copy request for your assistant', copied: 'Copied. Paste it to your assistant.', copyFail: 'Select the message and copy it.', message: 'Message for your assistant',
        prompt: 'Please visit my book “{b}” in Mnfz. Read my notes and highlights, find what each note asks for, and answer under each one. Group useful links and check that each one opens.',
        connect: 'Connect an Assistant', noone: 'No connected assistant can read and answer your notes yet. Connect one and allow “Read my notes” and “Suggest notes and highlights”.',
        signin: 'Sign in so your assistant can reach this book.', save: 'Save as a document', docTitle: 'Notes and answers', from: 'Saved from Mnfz on {d}', more: 'Links',
        video: 'Video', article: 'Article', paper: 'Paper', book: 'Book', course: 'Course', tool: 'Tool', other: 'Link' },
    ar: { title: 'إجابات ملاحظاتي', close: 'إغلاق', by: 'إجابة من {a}', kept: 'محفوظة', keep: 'احتفاظ', dismiss: 'تجاهل', read: 'قراءة الإجابة', links1: 'رابط واحد', links: 'الروابط: {n}',
        mine: 'ملاحظتك', marked: 'ظلّلت هذا المقطع', page: 'صفحة {p}', none: 'لا توجد إجابات بعد. اكتب ما تريده في أي ملاحظة، مثل «فيديوهات عن هذا القسم»، ثم اطلب من المساعد زيارة هذا الكتاب.',
        waiting0: 'لكل ملاحظة إجابة.', waiting1: 'ملاحظة واحدة بلا إجابة بعد.', waiting: 'ملاحظات بلا إجابة بعد: {n}.',
        ask: 'نسخ الطلب للمساعد', copied: 'تم النسخ. الصقه لدى المساعد.', copyFail: 'حدّد الرسالة وانسخها.', message: 'رسالة للمساعد',
        prompt: 'من فضلك زُر كتابي «{b}» في منفذ. اقرأ ملاحظاتي وما ظلّلته، وابحث عمّا تطلبه كل ملاحظة، ثم أجب تحت كل واحدة. رتّب الروابط المفيدة في مجموعات وتأكد من أن كل رابط يعمل.',
        connect: 'ربط مساعد', noone: 'لا يوجد مساعد مرتبط يمكنه قراءة ملاحظاتك والإجابة عنها. اربط مساعدًا واسمح بـ«قراءة ملاحظاتي» و«اقتراح ملاحظات وتظليل».',
        signin: 'سجّل الدخول ليصل المساعد إلى هذا الكتاب.', save: 'حفظ كمستند', docTitle: 'الملاحظات والإجابات', from: 'حُفظ من منفذ في {d}', more: 'روابط',
        video: 'فيديو', article: 'مقال', paper: 'بحث', book: 'كتاب', course: 'دورة', tool: 'أداة', other: 'رابط' },
};
const lang = () => (document.documentElement.lang === 'ar' ? 'ar' : 'en');
const t = (k, v) => (STR[lang()][k] || k).replace(/\{(\w)\}/g, (_, n) => v[n]);
const linksLabel = (n) => (n === 1 ? t('links1') : t('links', { n }));

const isAnswer = (n) => n.kind === 'answer' && isAssistant(n);
const linksOf = (n) => ((n.geometry && n.geometry.resources) || []).filter((r) => /^https:\/\//.test(r.url || ''));
const parentOf = (n) => (isAnswer(n) && n.review !== 'hidden' && n.review !== 'dismissed'
    && stickyNotes.find((x) => x.id === n.parent_id && !isAssistant(x))) || null;
const answersTo = (note) => stickyNotes.filter((n) => isAnswer(n) && n.parent_id === note.id && parentOf(n)).sort((a, b) => a.ts - b.ts);
const isMine = (n) => !isAssistant(n) && n.kind !== 'answer' && n.source !== 'agent' && n.source !== 'hermes' && ((n.text || '').trim() || (n.quote || '').trim());
const byPlace = (a, b) => a.page - b.page || (a.startIdx || 0) - (b.startIdx || 0) || String(a.id).localeCompare(String(b.id));

/* Links sorted under the assistant's own headings, in the order they first appear. */
function grouped(note) {
    const groups = new Map();
    for (const link of linksOf(note)) {
        const name = (link.group || '').trim();
        if (!groups.has(name)) groups.set(name, []);
        groups.get(name).push(link);
    }
    return [...groups];
}
const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ''); } catch (_) { return ''; } };
function linkList(note) {
    const box = h('div', { className: 'an-links' });
    for (const [name, links] of grouped(note)) {
        if (name) box.append(h('h4', { textContent: name, dir: 'auto' }));
        box.append(h('ul', {}, ...links.map((r) => h('li', {},
            h('a', { href: r.url, target: '_blank', rel: 'noopener noreferrer nofollow', textContent: r.title, dir: 'auto' }),
            h('span', { className: 'an-kind' }, t(r.kind) + ' · ', h('bdi', { textContent: host(r.url) })),
            r.why ? h('span', { className: 'an-why', textContent: r.why, dir: 'auto' }) : null))));
    }
    return box;
}

/* Beside the page: a short preview under the reader's own words. The full answer opens in the panel. */
function preview(note) {
    return answersTo(note).map((a) => {
        const n = linksOf(a).length;
        return h('div', { className: 'an-preview', 'data-answer': a.id },
            h('div', { className: 'an-by', textContent: t('by', { a: a.author }), dir: 'auto' }),
            h('div', { className: 'an-short', textContent: a.text, dir: 'auto' }),
            btn(t('read') + (n ? ' · ' + linksLabel(n) : ''), () => open(note.id), { className: 'an-open' }));
    });
}

let panel;
const bookName = () => String(currentFileName || '').replace(/\.pdf$/i, '') || 'PDF';
const mine = () => stickyNotes.filter(isMine).sort(byPlace);
function entry(note) {
    const close = () => window.MnfzShell.closeLayer();
    return h('section', { className: 'an-entry', 'data-entry': note.id },
        h('button', { type: 'button', className: 'an-place', on: { click: () => { close(); setTimeout(() => jump(note.id), 60); } } },
            h('span', { textContent: t('page', { p: note.page }) }), note.quote ? h('q', { textContent: note.quote, dir: 'auto' }) : null),
        h('p', { className: 'an-mine', dir: 'auto' }, h('b', { textContent: (note.text || '').trim() ? t('mine') : t('marked') }), (note.text || '').trim() ? h('span', { textContent: note.text, dir: 'auto' }) : null),
        ...answersTo(note).map((a) => h('article', { className: 'an-answer', 'data-answer': a.id },
            h('div', { className: 'an-by', dir: 'auto', textContent: t('by', { a: a.author }) + (a.review === 'verified' ? ' · ' + t('kept') : '') }),
            h('div', { className: 'an-text', textContent: a.text, dir: 'auto' }), linkList(a),
            h('div', { className: 'note-actions' }, a.review === 'verified' ? null : btn(t('keep'), () => review(a, 'verify')), btn(t('dismiss'), () => review(a, 'dismiss'))))));
}
function ask() {
    const text = t('prompt', { b: bookName() });
    const field = h('textarea', { className: 'cn-field', readOnly: true, rows: 4, dir: 'auto', value: text, 'aria-label': t('message'), hidden: true });
    const status = h('p', { className: 'cn-status', role: 'status' });
    const connect = btn(t('connect'), () => { window.MnfzShell.closeLayer(); setTimeout(() => window.MnfzConnect.open(), 60); }, { className: 'h2-btn', hidden: true });
    const copy = btn(t('ask'), async () => {
        field.hidden = false;
        try { await navigator.clipboard.writeText(text); status.textContent = t('copied'); }
        catch (_) { field.focus(); field.select(); status.textContent = t('copyFail'); }
        try {
            const res = await fetch('/user/connections', { credentials: 'same-origin' });
            const able = res.ok && (await res.json()).connections.some((c) => ['notes:read', 'annotations:suggest'].every((s) => c.scopes.includes(s)));
            if (res.ok && !able) { status.textContent = t('noone'); connect.hidden = false; }
        } catch (_) {}
    }, { className: 'h2-btn primary' });
    return [copy, field, status, connect];
}
function fill() {
    const notes = mine(), answered = notes.filter((n) => answersTo(n).length), waiting = notes.length - answered.length;
    const signed = isSignedIn() && !isDesktop;
    panel.replaceChildren(...[
        h('header', {}, h('h2', { id: 'answersTitle', textContent: t('title') }), h('button', { type: 'button', className: 'h2-icon', innerHTML: window.MnfzShell.icon('close'), 'aria-label': t('close'), on: { click: () => window.MnfzShell.closeLayer() } })),
        h('p', { className: 'cn-help', textContent: !answered.length ? t('none') : !waiting ? t('waiting0') : waiting === 1 ? t('waiting1') : t('waiting', { n: waiting }) }),
        ...(signed ? (notes.length ? ask() : []) : [h('p', { className: 'cn-help', textContent: t('signin') })]),
        ...answered.map(entry),
        answered.length ? btn(t('save'), save, { className: 'h2-btn', id: 'answersSave' }) : null].filter(Boolean));
}
function open(id) {
    if (!panel) {
        panel = h('div', { className: 'h2-sheet an-sheet', id: 'answersSheet', hidden: true, role: 'dialog', 'data-sheet': '', 'aria-labelledby': 'answersTitle' });
        document.body.append(panel);
    }
    fill();
    window.MnfzShell.openLayer(panel);
    if (id) requestAnimationFrame(() => panel.querySelector(`[data-entry="${CSS.escape(id)}"]`)?.scrollIntoView({ block: 'start' }));
}
/* A new answer or a decision arrives while the panel is open. */
function refresh() {
    if (!panel || panel.hidden) return;
    const at = panel.scrollTop;
    fill();
    panel.scrollTop = at;
}

/* One self-contained page: opens anywhere, prints cleanly, and holds only what the panel shows. */
function save() {
    const node = document.implementation.createHTMLDocument(`${bookName()}: ${t('docTitle')}`);
    const make = (tag, text, ...kids) => { const el = node.createElement(tag); if (text) el.textContent = text; el.append(...kids.filter(Boolean)); return el; };
    const auto = (el) => { el.dir = 'auto'; return el; };
    node.documentElement.lang = lang();
    node.documentElement.dir = lang() === 'ar' ? 'rtl' : 'ltr';
    const charset = make('meta');
    charset.setAttribute('charset', 'utf-8');
    const view = make('meta');
    view.name = 'viewport';
    view.content = 'width=device-width,initial-scale=1';
    node.head.prepend(charset, view);
    node.head.append(make('style', 'body{max-width:720px;margin:40px auto;padding:0 20px;background:#FFFEFA;color:#1F1F1F;font:16px/1.65 system-ui,sans-serif;overflow-wrap:anywhere}'
        + 'h1{font-size:28px;line-height:1.3;margin:0}h2{font-size:14px;color:#50534F;margin:36px 0 6px}h3{font-size:15px;margin:14px 0 4px}blockquote{margin:0 0 10px;padding-inline-start:14px;border-inline-start:3px solid #0B57D0;color:#50534F}'
        + 'section{break-inside:avoid}ul{padding-inline-start:20px;margin:4px 0}li{margin:6px 0}a{color:#0B57D0}small{color:#50534F;display:block}.by{font-size:13px;color:#50534F;margin:14px 0 2px}.text{white-space:pre-wrap;margin:0}'));
    node.body.append(auto(make('h1', bookName())), make('small', `${t('docTitle')} · ${t('from', { d: new Date().toLocaleDateString(lang() === 'ar' ? 'ar' : 'en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) })}`));
    for (const note of mine().filter((n) => answersTo(n).length)) {
        const part = make('section', '', make('h2', t('page', { p: note.page })), note.quote ? auto(make('blockquote', note.quote)) : null,
            (note.text || '').trim() ? auto(make('p', '', make('strong', t('mine') + ': '), node.createTextNode(note.text))) : null);
        for (const a of answersTo(note)) {
            const by = make('p', t('by', { a: a.author })), text = auto(make('p', a.text));
            by.className = 'by';
            text.className = 'text';
            part.append(by, text);
            for (const [name, links] of grouped(a)) {
                part.append(auto(make('h3', name || t('more'))), make('ul', '', ...links.map((r) => {
                    const link = auto(make('a', r.title));
                    link.href = r.url;
                    return make('li', '', link, make('small', `${t(r.kind)} · ${host(r.url)}`), r.why ? auto(make('small', r.why)) : null);
                })));
            }
        }
        node.body.append(part);
    }
    const url = URL.createObjectURL(new Blob(['<!doctype html>\n' + node.documentElement.outerHTML], { type: 'text/html' }));
    const link = h('a', { href: url, download: `${bookName().replace(/[\\/:*?"<>|]+/g, ' ').trim()} - ${t('docTitle')}.html` });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
}

window.addEventListener('mnfz:account', () => { if (panel) { panel.replaceChildren(); panel.hidden = true; } });
window.MnfzAnswers = { parentOf, answersTo, preview, linkList, linksOf, open, refresh, title: () => t('title') };
}());
