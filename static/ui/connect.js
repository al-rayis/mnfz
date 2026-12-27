/* Connect an Assistant: one entry, four paths, connection management. */
(function () {
'use strict';
const STR = {
    en: {
        title: 'Connect an Assistant', close: 'Close', back: 'Back',
        signin: 'Sign in with Google to save work across devices', signinBtn: 'Sign in',
        question: 'Does your assistant let you add a connection?', copy: 'Copy Mnfz address',
        paste: 'Paste it in your assistant’s connection settings.',
        copied: 'Copied. Paste in connection settings.', copyFail: 'Select the address and copy it.',
        address: 'Mnfz address', chat: 'I only have a chat box', other: 'Other ways',
        legacy: 'Your older assistant connection no longer works. Connect your assistant again.', list: 'Connected assistants', none: 'No assistants are connected.', disconnect: 'Disconnect',
        hide: 'Hide its suggestions', hidden: 'Its suggestions are hidden.', books: 'Books', last: 'Last used {d}', never: 'Not used yet',
        ends: 'Ends {d}',
        pair: 'Ask for a pairing code', pairHelp: 'Send this message to your assistant. It replies with a short code.',
        message: 'Can you pair with my Mnfz library using the connection details at {url}? If you can keep the sign-in details private, show me only the Mnfz approval link and matching code. Otherwise I’ll share a short reading brief.',
        copyMsg: 'Copy message', code: 'Code from your assistant', review: 'Review request',
        browser: 'Use this browser', browserHelp: 'Your assistant works in this signed-in browser while you watch. You review and save every change yourself.', openMnjm: 'Open Mnjm',
        briefTitle: 'Share a reading brief', choose: 'Book', allIdeas: 'All my ideas', notes: 'Include my notes',
        preview: 'Preview brief', copyBrief: 'Copy brief', briefHelp: 'This is exactly what leaves Mnfz. Edit anything you want to remove.',
        reply: 'Paste the reply here', reviewReply: 'Review changes', save: 'Save selected',
        saved: 'Saved {n} ideas and connections.', choosePassage: 'Choose a passage for {n} note(s).',
        unmatched: 'Not recognised', duplicate: 'Already in Mnjm', idea: 'Idea', connection: 'Connection', note: 'Note',
        choose_book: 'Choose a book above to keep this note', unknown_category: 'Unknown category', unknown_connection: 'Unknown connection',
        failed: 'That did not work. Try again.',
        details: 'Details', isOn: 'Connected', isPaused: 'Paused', pause: 'Pause', resume: 'Resume', pausedNow: 'Paused. It cannot read or suggest until you resume it.', resumedNow: 'It can work again.',
        can: 'It can', cannot: 'It cannot', 'can_books:read': 'Read these books', 'can_notes:read': 'Read your notes', 'can_annotations:suggest': 'Suggest up to 3 marks on a page', 'can_mnjm:read': 'Read your ideas in Mnjm',
        'can_mnjm:suggest': 'Suggest ideas for Mnjm', 'can_pdf:add': 'Add books to your library', can_answer: 'Answer your notes', can_never: 'Change or delete anything of yours',
        did: 'What it did', didMark: 'Marked page {p} of {b}', didIdea: 'Suggested an idea for Mnjm', didAnswer: 'Answered your note on page {p} of {b}', didNothing: 'It has not added anything yet.', didNote: 'This lists what it added. Reading a page is not recorded.', gone: 'a removed book', view: 'View',
        r_proposed: 'Waiting for you', r_verified: 'Kept', r_hidden: 'Hidden', r_dismissed: 'Dismissed', r_unreviewed: 'Waiting for you',
    },
    ar: {
        title: 'ربط مساعد', close: 'إغلاق', back: 'رجوع',
        signin: 'سجّل الدخول بحساب Google لحفظ عملك على أجهزتك', signinBtn: 'تسجيل الدخول',
        question: 'هل يتيح لك المساعد إضافة اتصال؟', copy: 'نسخ عنوان منفذ',
        paste: 'الصقه في إعدادات الربط لدى المساعد.',
        copied: 'تم النسخ. الصق العنوان في إعدادات الربط.', copyFail: 'حدّد العنوان وانسخه.',
        address: 'عنوان منفذ', chat: 'لا أرى سوى المحادثة', other: 'طرق أخرى',
        legacy: 'توقف ربط المساعد القديم. اربط المساعد من جديد.', list: 'المساعدون المرتبطون', none: 'لا يوجد مساعد مرتبط.', disconnect: 'قطع الاتصال',
        hide: 'إخفاء اقتراحاته', hidden: 'تم إخفاء اقتراحاته.', books: 'الكتب', last: 'آخر استخدام {d}', never: 'لم يُستخدم بعد',
        ends: 'ينتهي {d}',
        pair: 'طلب رمز ربط', pairHelp: 'أرسل هذه الرسالة إلى المساعد، وسيرد برمز قصير.',
        message: 'هل يمكنك ربط مكتبتي في منفذ باستخدام معلومات الربط في {url}؟ إذا كان بإمكانك حفظ بيانات الدخول بسرية، أرسل لي رابط الموافقة من منفذ ورمز المطابقة فقط. وإلا فسأشارك معك ملخصًا قصيرًا.',
        copyMsg: 'نسخ الرسالة', code: 'الرمز من المساعد', review: 'مراجعة الطلب',
        browser: 'استخدام هذا المتصفح', browserHelp: 'يعمل المساعد في هذا المتصفح وأنت تتابع، وتراجع كل تغيير وتحفظه بنفسك.', openMnjm: 'فتح منجم',
        briefTitle: 'مشاركة ملخص قراءة', choose: 'الكتاب', allIdeas: 'كل أفكاري', notes: 'تضمين ملاحظاتي',
        preview: 'معاينة الملخص', copyBrief: 'نسخ الملخص', briefHelp: 'هذا بالضبط ما يخرج من منفذ. احذف ما لا تريد مشاركته.',
        reply: 'الصق الرد هنا', reviewReply: 'مراجعة التغييرات', save: 'حفظ المحدد',
        saved: 'حُفظت {n} من الأفكار والروابط.', choosePassage: 'اختر مقطعًا لعدد {n} من الملاحظات.',
        unmatched: 'غير معروف', duplicate: 'موجود في منجم', idea: 'فكرة', connection: 'رابط', note: 'ملاحظة',
        choose_book: 'اختر كتابًا أعلاه للاحتفاظ بهذه الملاحظة', unknown_category: 'تصنيف غير معروف', unknown_connection: 'رابط غير معروف',
        failed: 'لم ينجح ذلك. حاول مرة أخرى.',
        details: 'التفاصيل', isOn: 'متصل', isPaused: 'متوقف مؤقتًا', pause: 'إيقاف مؤقت', resume: 'استئناف', pausedNow: 'توقف مؤقتًا. لا يقرأ ولا يقترح حتى تستأنفه.', resumedNow: 'يمكنه العمل من جديد.',
        can: 'يستطيع', cannot: 'لا يستطيع', 'can_books:read': 'قراءة هذه الكتب', 'can_notes:read': 'قراءة ملاحظاتك', 'can_annotations:suggest': 'اقتراح 3 علامات في الصفحة كحد أقصى', 'can_mnjm:read': 'قراءة أفكارك في منجم',
        'can_mnjm:suggest': 'اقتراح أفكار لمنجم', 'can_pdf:add': 'إضافة كتب إلى مكتبتك', can_answer: 'الإجابة عن ملاحظاتك', can_never: 'تغيير أو حذف أي شيء يخصك',
        did: 'ماذا فعل', didMark: 'وضع علامة في صفحة {p} من {b}', didIdea: 'اقترح فكرة لمنجم', didAnswer: 'أجاب عن ملاحظتك في صفحة {p} من {b}', didNothing: 'لم يُضف شيئًا بعد.', didNote: 'هذه قائمة بما أضافه. قراءة الصفحات لا تُسجَّل.', gone: 'كتاب محذوف', view: 'عرض',
        r_proposed: 'بانتظارك', r_verified: 'محتفظ به', r_hidden: 'مخفي', r_dismissed: 'متجاهَل', r_unreviewed: 'بانتظارك',
    },
};
const lang = () => window.MnfzShell.lang();
const t = (k, v) => (STR[lang()][k] || k).replace(/\{(\w+)\}/g, (_, n) => v[n]);
const date = (s) => new Date(s * 1000).toLocaleDateString(lang() === 'ar' ? 'ar' : 'en-GB', { day: 'numeric', month: 'short' });
const el = (tag, props = {}, ...kids) => {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
        if (k === 'on') Object.entries(v).forEach(([name, fn]) => node.addEventListener(name, fn));
        else if (k in node && k !== 'list') node[k] = v;
        else node.setAttribute(k, v);
    });
    node.append(...kids.filter(Boolean));
    return node;
};
const button = (label, run, cls = '') => el('button', { type: 'button', className: 'h2-btn ' + cls, textContent: label, on: { click: run } });
const para = (text, cls = 'cn-help') => el('p', { className: cls, textContent: text });

let sheet, body, status, view = 'start';

async function copy(text, field, done) {
    try {
        await navigator.clipboard.writeText(text);
        status.textContent = done;
    } catch (_) {          // clipboard blocked: leave a selected, readable field
        field.focus();
        field.select();
        status.textContent = t('copyFail');
    }
}

const api = async (url, options) => {
    const res = await fetch(url, { credentials: 'same-origin', headers: _workspaceHeaders(), ...options });
    const data = await res.json();
    if (!res.ok) throw new Error((data.error && data.error.message) || data.error || t('failed'));
    return data;
};

const VIEWS = {
    start() {
        const address = location.origin + '/mcp';
        const field = el('input', { className: 'cn-field', readOnly: true, value: address, dir: 'ltr', 'aria-label': t('address') });
        const list = el('div', { className: 'cn-list' });
        const nodes = [];
        if (!isSignedIn()) {
            nodes.push(para(t('signin')), button(t('signinBtn'), () => { window.MnfzShell.closeLayer(); openAuthModal(); }, 'primary'));
        } else {
            nodes.push(para(t('question'), 'cn-question'), button(t('copy'), () => copy(address, field, t('copied')), 'primary cn-wide'), field, para(t('paste')));
        }
        nodes.push(el('div', { className: 'cn-row' }, button(t('chat'), () => show('brief')), isSignedIn() ? button(t('other'), () => show('other')) : null));
        if (isSignedIn()) {
            nodes.push(el('h3', { textContent: t('list') }), list);
            loadConnections(list);
        }
        return nodes;
    },
    other() {
        const url = location.origin + '/connect';
        const message = el('textarea', { className: 'cn-field', readOnly: true, rows: 5, dir: 'auto', value: t('message', { url }) });
        const code = el('input', { className: 'cn-field', dir: 'ltr', autocomplete: 'off', placeholder: 'MNFZ-XXXXXX', 'aria-label': t('code') });
        return [
            el('h3', { textContent: t('pair') }), para(t('pairHelp')), message,
            button(t('copyMsg'), () => copy(message.value, message, t('copied'))),
            el('label', { textContent: t('code') }), code,
            button(t('review'), () => { if (code.value.trim()) location.assign('/pair?code=' + encodeURIComponent(code.value.trim())); }, 'primary'),
            el('h3', { textContent: t('browser') }), para(t('browserHelp')),
            button(t('openMnjm'), () => location.assign('/mnjm')),
        ];
    },
    brief() {
        const select = el('select', { className: 'cn-field', 'aria-label': t('choose') }, el('option', { value: '', textContent: t('allIdeas') }),
            ...getAttachableSpaceDocs().map((d) => el('option', { value: d.serverDocId || d.id, textContent: String(d.fileName || d.id).replace(/\.pdf$/i, '') })));
        const withNotes = el('input', { type: 'checkbox' });
        const out = el('textarea', { className: 'cn-field', rows: 7, dir: 'auto', hidden: true, 'aria-label': t('copyBrief') });
        const copyOut = button(t('copyBrief'), () => copy(out.value, out, t('copied')), 'primary');
        copyOut.hidden = true;
        const reply = el('textarea', { className: 'cn-field', rows: 5, dir: 'auto', 'aria-label': t('reply') });
        const rows = el('div', { className: 'cn-list' });
        const preview = button(t('preview'), async () => {
            try {
                const q = new URLSearchParams({ limit: '8', notes: withNotes.checked ? '1' : '0' });
                if (select.value) q.set('doc_id', select.value);
                out.value = (await api('/api/kg/brief?' + q)).brief_markdown.replace(/\s*\(`doc_id: [0-9a-f]+`,/g, ' (');
                out.hidden = false;
                copyOut.hidden = false;
            } catch (e) { status.textContent = e.message; }
        });
        const review = button(t('reviewReply'), async () => {
            const text = reply.value.trim();
            if (!text) return;
            try {
                const data = await api('/api/kg/import', { method: 'POST', body: JSON.stringify({ mode: 'preview', text, doc_id: select.value }) });
                const boxes = data.rows.map((r) => {
                    const box = el('input', { type: 'checkbox', checked: !r.problem, disabled: !!r.problem, value: r.key });
                    const extra = r.problem ? t(r.problem) : r.duplicate ? t('duplicate') : '';
                    return el('label', { className: 'cn-check' }, box, el('span', { dir: 'auto', textContent: `${t(r.type)}: ${r.text}${extra ? ' (' + extra + ')' : ''}` }));
                });
                const save = button(t('save'), async () => {
                    try {
                        const selected = [...rows.querySelectorAll('input:checked')].map((b) => Number(b.value));
                        const done = await api('/api/kg/import', { method: 'POST', body: JSON.stringify({ mode: 'confirm', text, doc_id: select.value, digest: data.digest, selected }) });
                        const n = done.entities_added + done.entities_merged + done.relations_added;
                        rows.replaceChildren();
                        status.textContent = t('saved', { n }) + (done.notes_needing_passage ? ' ' + t('choosePassage', { n: done.notes_needing_passage }) : '');
                    } catch (e) { status.textContent = e.message; }
                }, 'primary');
                const unknown = data.unmatched.length ? para(`${t('unmatched')}: ${data.unmatched.join(' · ')}`) : null;
                rows.replaceChildren(...boxes, ...[unknown, save].filter(Boolean));
            } catch (e) { status.textContent = e.message; }
        });
        return [
            el('h3', { textContent: t('briefTitle') }), el('label', { textContent: t('choose') }), select,
            el('label', { className: 'cn-check' }, withNotes, el('span', { textContent: t('notes') })),
            preview, para(t('briefHelp')), out, copyOut,
            el('label', { textContent: t('reply') }), reply, review, rows,
        ];
    },
};

const standing = (c) => `${t(c.paused ? 'isPaused' : 'isOn')} · ${t('ends', { d: date(c.expires_at) })}`;
let chosen = null;
const ORDER = ['books:read', 'annotations:suggest', 'notes:read', 'answer', 'mnjm:read', 'mnjm:suggest', 'pdf:add'];
const may = (c, k) => (k === 'answer' ? ['notes:read', 'annotations:suggest'] : [k]).every((s) => c.scopes.includes(s));

/* One assistant: what it can do, what it cannot, what it did, and how to stop it. */
VIEWS.assistant = () => {
    const c = chosen, url = '/user/connections/' + encodeURIComponent(c.id);
    const state = para(standing(c), 'cn-question');
    const items = (keys, books) => el('ul', { className: 'cn-plain' }, ...keys.map((k) => el('li', { dir: 'auto', textContent: books && k === 'books:read' && c.books.length ? `${t('can_' + k)}: ${c.books.join(lang() === 'ar' ? '، ' : ', ')}` : t('can_' + k) })));
    const did = el('div', { className: 'cn-list' }, para('…'));
    const run = (work, after) => async (e) => {
        const b = e.currentTarget;
        b.disabled = true;
        status.textContent = '';
        try { await work(); after(); } catch (err) { status.textContent = err.message; }
        b.disabled = false;
    };
    const pause = button(t(c.paused ? 'resume' : 'pause'), run(() => api(url, { method: 'PATCH', body: JSON.stringify({ paused: !c.paused }) }), () => {
        c.paused = !c.paused;
        state.textContent = standing(c);
        pause.textContent = t(c.paused ? 'resume' : 'pause');
        status.textContent = t(c.paused ? 'pausedNow' : 'resumedNow');
    }), 'primary');
    api(url + '/activity').then((data) => did.replaceChildren(...(data.activity.length ? data.activity.map((a) => el('div', { className: 'cn-did' },
        el('span', { dir: 'auto', textContent: a.kind === 'idea' ? t('didIdea') : t(a.kind === 'answer' ? 'didAnswer' : 'didMark', { p: a.page, b: a.book || t('gone') }) }), a.text ? el('q', { dir: 'auto', textContent: a.text }) : null,
        el('span', { className: 'cn-help', textContent: `${t('r_' + a.review) || ''} · ${date(a.at)}` }),
        a.available && !['dismissed', 'hidden'].includes(a.review) ? button(t('view'), () => { window.MnfzShell.closeLayer(); setTimeout(() => openDocAtDeepLink(a.doc_id, a.page, a.id), 60); }) : null))
        : [para(t('didNothing'))]))).catch((err) => did.replaceChildren(para(err.message)));
    return [
        el('h3', { textContent: c.label, dir: 'auto' }), state,
        el('div', { className: 'cn-row' }, pause, button(t('disconnect'), run(() => api(url, { method: 'DELETE' }), () => show('start')))),
        el('h3', { textContent: t('can') }), items(ORDER.filter((k) => may(c, k)), true),
        el('h3', { textContent: t('cannot') }), items([...ORDER.filter((k) => !may(c, k)), 'never']),
        el('h3', { textContent: t('did') }), did, para(t('didNote')),
        button(t('hide'), run(() => api(url + '/hide-suggestions', { method: 'POST' }), () => { status.textContent = t('hidden'); window.MnfzSync?.flush(); })),
    ];
};

async function loadConnections(list) {
    try {
        const data = await api('/user/connections');
        if (!data.connections.length) { list.replaceChildren(para(t(data.legacy ? 'legacy' : 'none'), data.legacy ? 'cn-question' : 'cn-help')); return; }
        list.replaceChildren(...data.connections.map((c) => el('div', { className: 'cn-card' },
            el('strong', { textContent: c.label, dir: 'auto' }), para(standing(c)),
            el('div', { className: 'cn-row' }, button(t('details'), () => { chosen = c; show('assistant'); }, 'primary')))));
    } catch (e) { list.replaceChildren(para(e.message)); }
}

function show(name) {
    view = name;
    status.textContent = '';
    sheet.querySelector('h2').textContent = t('title');
    const back = sheet.querySelector('.cn-back');
    back.hidden = name === 'start';
    back.textContent = t('back');
    sheet.querySelector('.cn-close').setAttribute('aria-label', t('close'));
    body.replaceChildren(...VIEWS[name]());
}

function build() {
    const close = el('button', { type: 'button', className: 'h2-icon cn-close', innerHTML: window.MnfzShell.icon('close'), on: { click: () => window.MnfzShell.closeLayer() } });
    const back = button('', () => show('start'), 'cn-back');
    body = el('div', { className: 'cn-body' });
    status = el('p', { className: 'cn-status', role: 'status', 'aria-live': 'polite' });
    sheet = document.getElementById('agentGatewayModalOverlay');
    sheet.replaceChildren(el('header', {}, back, el('h2', { id: 'connectTitle' }), close), body, status);
}

window.MnfzConnect = {
    open() {
        if (!sheet) build();
        show('start');
        window.MnfzShell.openLayer(sheet);
    },
};
}());
