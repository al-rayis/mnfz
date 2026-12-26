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

async function loadConnections(list) {
    try {
        const data = await api('/user/connections');
        if (!data.connections.length) { list.replaceChildren(para(t(data.legacy ? 'legacy' : 'none'), data.legacy ? 'cn-question' : 'cn-help')); return; }
        list.replaceChildren(...data.connections.map((c) => el('div', { className: 'cn-card' },
            el('strong', { textContent: c.label, dir: 'auto' }),
            para(c.scopes.map((s) => ({ en: { 'books:read': 'Read books', 'notes:read': 'Read notes', 'annotations:suggest': 'Suggest marks', 'mnjm:read': 'Read Mnjm', 'mnjm:suggest': 'Suggest ideas', 'pdf:add': 'Add PDFs' }, ar: { 'books:read': 'قراءة الكتب', 'notes:read': 'قراءة الملاحظات', 'annotations:suggest': 'اقتراح تظليل', 'mnjm:read': 'قراءة منجم', 'mnjm:suggest': 'اقتراح أفكار', 'pdf:add': 'إضافة ملفات' } }[lang()][s])).join(' · ')),
            para(`${t('books')}: ${c.books.join(', ') || '—'}`),
            para(`${c.last_used_at ? t('last', { d: date(c.last_used_at) }) : t('never')} · ${t('ends', { d: date(c.expires_at) })}`),
            el('div', { className: 'cn-row' },
                button(t('disconnect'), async () => { await api('/user/connections/' + c.id, { method: 'DELETE' }); loadConnections(list); }),
                button(t('hide'), async () => { await api(`/user/connections/${c.id}/hide-suggestions`, { method: 'POST' }); status.textContent = t('hidden'); })))));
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
