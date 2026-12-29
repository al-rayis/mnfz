/* Read together inside Mnfz: the list of shared books, starting one, joining by link, and who is let in. */
(function () {
'use strict';
const { h, button, logo, lang } = window.MnfzTogether;
const STR = {
    en: { h: 'Read together', p: 'Share one book with people you choose. Everyone, and any assistant they bring, sees new notes as they are written.', mine: 'Shared books', none: 'Nothing shared yet.',
        start: 'Share a book', pick: 'Which book?', noBooks: 'Your library has no saved books yet. Add one in Mnfz first.', people: '{n} people', how: 'How do people see the pages?',
        own: 'Everyone uses their own copy', ownP: 'Best for a book someone else published. People with the same file in their Mnfz library see the pages. Others see only the notes and the short quotes in them.',
        pages: 'I share the pages', pagesP: 'Only if you wrote it, it is free to share, or the publisher allows it.', from: 'From page', to: 'To page', may: 'I may share these pages with the people I invite.',
        create: 'Create', cancel: 'Cancel', close: 'Done', share: 'People', signin: 'Sign in to Mnfz first', signinP: 'Sign in, then open the invitation link again.', open: 'Open Mnfz',
        invite: 'Invite with a link', inviteP: 'Anyone who has the link and signs in can join. A new link turns the old one off. It opens this book only, never your library or your own notes.', can: 'People who join can', write: 'read and write notes', read: 'only read',
        make: 'Make a link', copy: 'Copy link', copied: 'Copied', stop: 'Turn link off', stopped: 'The link is off. People already here stay.', isOn: 'A link is on. Make a new one if you lost it.', remove: 'Remove', leave: 'Leave this book', end: 'Stop sharing and erase the notes', sure: 'Press again to erase for everyone',
        owner: 'shared this book', assistant: 'Assistant, with {n}', help: 'Bring your assistant', helpP: 'In your assistant, connect to Mnfz as usual. On the approval page choose “Or let it into a shared book only”. It joins this book and sees nothing else of yours.',
        locked: 'Add your copy', seen: 'People here see your name, not your email.', gone: 'This shared book is not open to you any more.' },
    ar: { h: 'القراءة معًا', p: 'شارك كتابًا واحدًا مع من تختار. يرى الجميع، ومعهم أي مساعد يحضرونه، الملاحظات الجديدة لحظة كتابتها.', mine: 'الكتب المشتركة', none: 'لا توجد كتب مشتركة بعد.',
        start: 'مشاركة كتاب', pick: 'أي كتاب؟', noBooks: 'لا توجد كتب محفوظة في مكتبتك. أضف كتابًا في منفذ أولًا.', people: 'عدد الأشخاص: {n}', how: 'كيف يرى الناس الصفحات؟',
        own: 'كل شخص يستخدم نسخته', ownP: 'الأفضل لكتاب نشره غيرك. من لديه الملف نفسه في مكتبته في منفذ يرى الصفحات. ويرى الآخرون الملاحظات والاقتباسات القصيرة فقط.',
        pages: 'أشارك الصفحات بنفسي', pagesP: 'فقط إن كنت كاتبه، أو كانت مشاركته مسموحة للجميع، أو أذن الناشر بذلك.', from: 'من صفحة', to: 'إلى صفحة', may: 'يحق لي مشاركة هذه الصفحات مع من أدعوهم.',
        create: 'إنشاء', cancel: 'إلغاء', close: 'تم', share: 'الأشخاص', signin: 'سجّل الدخول إلى منفذ أولًا', signinP: 'سجّل الدخول ثم افتح رابط الدعوة مرة أخرى.', open: 'فتح منفذ',
        invite: 'ادعُ برابط', inviteP: 'ينضم كل من لديه الرابط بعد تسجيل الدخول. الرابط الجديد يوقف القديم. يفتح هذا الكتاب فقط، لا مكتبتك ولا ملاحظاتك الخاصة.', can: 'من ينضم يمكنه', write: 'القراءة وكتابة الملاحظات', read: 'القراءة فقط',
        make: 'إنشاء رابط', copy: 'نسخ الرابط', copied: 'نُسخ', stop: 'إيقاف الرابط', stopped: 'أُوقف الرابط. يبقى من انضم من قبل.', isOn: 'يوجد رابط يعمل. أنشئ رابطًا جديدًا إن فقدته.', remove: 'إزالة', leave: 'مغادرة هذا الكتاب', end: 'إيقاف المشاركة ومحو الملاحظات', sure: 'اضغط مرة أخرى للمحو عند الجميع',
        owner: 'شارك هذا الكتاب', assistant: 'مساعد، مع {n}', help: 'أحضر مساعدك', helpP: 'اربط مساعدك بمنفذ كالمعتاد، ثم اختر في صفحة الموافقة «أو أدخله إلى كتاب مشترك فقط». ينضم إلى هذا الكتاب ولا يرى أي شيء آخر يخصك.',
        locked: 'أضف نسختك', seen: 'يرى من هنا اسمك، لا بريدك.', gone: 'لم يعد هذا الكتاب المشترك مفتوحًا لك.' },
};
/* The server explains itself in English; these are the ones a reader is likely to meet. */
const ERRORS_AR = { BOOK_UNAVAILABLE: 'أضف نسختك من هذا الكتاب إلى منفذ لترى صفحاته هنا.', INVALID_INPUT: 'راجع ما أدخلته. لمشاركة الصفحات أكّد أن ذلك يحق لك.', PAGE_OUT_OF_RANGE: 'هذه الصفحات غير موجودة في الكتاب.',
    NOT_FOUND: 'أُوقفت هذه الدعوة أو لم يعد هذا متاحًا. اطلب دعوة جديدة.', SCOPE_REQUIRED: 'يمكنك القراءة هنا دون تغيير.', RATE_LIMITED: 'انتظر قليلًا ثم حاول.', DENSITY_LIMIT: 'اكتمل العدد المسموح في هذا الكتاب المشترك.',
    UNLOCK_REQUIRED: 'هذا الملف محمي بكلمة مرور.', SIGN_IN_REQUIRED: 'سجّل الدخول للمتابعة.' };
const t = (k, v = {}) => STR[lang()][k].replace(/\{(\w)\}/g, (_, n) => v[n] ?? '');
const root = document.getElementById('app');
const api = async (method, path, body) => {
    const res = await fetch('/api/together' + path, { method, credentials: 'same-origin', headers: body ? { 'Content-Type': 'application/json' } : {}, body: body && JSON.stringify(body) });
    const out = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error((lang() === 'ar' && (ERRORS_AR[out.error?.code] || 'تعذّر ذلك. حاول مرة أخرى.')) || out.error?.message || ''), { status: res.status, code: out.error?.code });
    return out;
};

/* Live, without a held-open connection, and without keeping the server awake for nothing. It asks often while people are
 * writing and less when they are quiet, and only while someone else is here too or something was just said. A reader who is
 * alone asks when they touch the page, not on a clock. Nothing is asked when the page is hidden or left alone. */
function source(id) {
    let cursor = 0, page = 0, on = null, timer = null, touched = Date.now(), changed = Date.now(), last = 0, busy = false, again = false, ended = false, company = false;
    const REST = 3 * 60e3, ALONE = 60e3, GAP = 15e3;
    const every = () => (Date.now() - changed < 60e3 ? 2500 : 8000);
    const resting = () => Date.now() - touched > REST || (!company && Date.now() - changed > ALONE);
    const plan = (ms) => { clearTimeout(timer); if (!ended) timer = setTimeout(() => (resting() ? on.state('paused') : ask()), ms); };
    async function ask() {
        if (ended || document.hidden) return;
        if (busy) { again = true; return; }
        clearTimeout(timer);
        busy = true; again = false; last = Date.now();
        let wait = every();
        try {
            const got = await api('GET', `/${id}/live?after=${cursor}&page=${page}`);
            cursor = got.cursor;
            if (got.notes.length) { changed = Date.now(); wait = 2500; }
            const others = got.people.some((p) => p.id !== got.me && p.here);
            if (others && !company) changed = Date.now();
            company = others;
            on.news(got); on.state('live');
        } catch (err) {
            if (err.status === 404 || err.status === 401) { ended = true; on.gone(t('gone')); }
            on.state('lost'); wait = 10000;
        }
        busy = false;
        plan(again ? 50 : wait);
    }
    const wake = () => { const slept = resting(); touched = Date.now(); if (on && slept && Date.now() - last > GAP) ask(); };
    ['pointerdown', 'keydown', 'scroll'].forEach((e) => window.addEventListener(e, wake, { passive: true }));
    document.addEventListener('visibilitychange', () => { if (!document.hidden) { touched = changed = Date.now(); if (on) ask(); } });
    return {
        info: () => api('GET', '/' + id), page: (n) => api('GET', `/${id}/page/${n}`),
        watch(handlers) { on = handlers; ask(); }, wake() { touched = changed = Date.now(); ask(); },
        look(n) { page = n; touched = Date.now(); if (on) ask(); },
        async write({ ask: _, ...note }) { const out = await api('POST', `/${id}/notes`, note); changed = touched = Date.now(); if (on) ask(); return out.note; },
        remove: (note) => api('DELETE', `/${id}/notes/${note}`),
    };
}

function dialog(...kids) {
    const box = h('dialog', { on: { close: () => box.remove(), click: (e) => { if (e.target === box) box.close(); } } }, h('div', {}, ...kids));
    root.append(box);
    box.showModal();
    return box;
}
const switches = (redraw) => [
    h('button', { type: 'button', className: 'tg-btn tg-wide', textContent: lang() === 'ar' ? 'English' : 'العربية', on: { click: () => {
        MnfzTogether.setLang(lang() === 'ar' ? 'en' : 'ar'); try { localStorage.setItem('mnfz-ui-lang', lang()); } catch (_) {} redraw(); } } })];

async function peopleDialog(id) {
    const note = h('p', { className: 'tg-sub', role: 'status' });
    const list = h('div', { className: 'tg-list' }), inviting = h('div', { className: 'tg-list' });
    const box = dialog(h('h2', { textContent: t('share') }), list, inviting, h('h2', { textContent: t('help') }), h('p', { className: 'tg-sub', textContent: t('helpP') }), h('p', { className: 'tg-sub', textContent: t('seen') }), note);
    const foot = h('div', { className: 'row' });
    box.firstChild.append(foot);
    const act = (run) => async () => { try { await run(); await draw(); } catch (err) { note.textContent = err.message; } };
    async function draw() {
        const info = await api('GET', '/' + id), owner = info.role === 'owner';
        list.replaceChildren(...info.people.map((p) => h('div', { className: 'tg-row' }, h('span', { dir: 'auto', textContent: p.name }, h('small', { textContent: p.kind === 'assistant' ? t('assistant', { n: p.with }) : t(p.role) })),
            (p.kind === 'assistant' ? owner || p.mine : owner && p.role !== 'owner') ? button(t('remove'), act(() => api('DELETE', `/${id}/people/${p.id}`))) : null)));
        if (owner && !inviting.childElementCount) {
            const role = h('select', { 'aria-label': t('can') }, h('option', { value: 'write', textContent: t('write') }), h('option', { value: 'read', textContent: t('read') }));
            const link = h('input', { type: 'text', readOnly: true, dir: 'ltr', hidden: true, 'aria-label': t('invite') });
            const copy = button(t('copy'), async () => { link.select(); try { await navigator.clipboard.writeText(link.value); copy.textContent = t('copied'); } catch (_) {} });
            copy.hidden = true;
            const stop = button(t('stop'), act(async () => { await api('DELETE', `/${id}/invite`); link.hidden = copy.hidden = stop.hidden = true; note.textContent = t('stopped'); }));
            stop.hidden = !info.invite;
            if (info.invite) note.textContent = t('isOn');
            inviting.append(h('h2', { textContent: t('invite') }), h('p', { className: 'tg-sub', textContent: t('inviteP') }), h('label', {}, t('can'), role), link,
                h('div', { className: 'row' }, stop, copy, button(t('make'), async () => {
                    const made = await api('POST', `/${id}/invite`, { role: role.value });
                    link.value = `${location.origin}/together#join=${made.token}`;        // after the #, so it never reaches a server log
                    link.hidden = copy.hidden = stop.hidden = false; copy.textContent = t('copy'); note.textContent = '';
                }, 'go')));
        }
        let sure = false;
        const end = owner ? button(t('end'), async () => { if (!sure) { sure = true; end.textContent = t('sure'); return; } await api('DELETE', '/' + id); location.href = '/together'; })
            : button(t('leave'), async () => { await api('DELETE', `/${id}/people/${info.me}`); location.href = '/together'; });
        foot.replaceChildren(end, button(t('close'), () => box.close(), 'go'));
    }
    await draw();
}

function startDialog(library) {
    const error = h('p', { className: 'tg-error', role: 'alert' });
    const book = h('select', { 'aria-label': t('pick') }, ...library.map((b) => h('option', { value: b.doc_id, textContent: b.title.replace(/\.pdf$/i, '') })));
    const first = h('input', { type: 'number', min: 1, value: 1 }), last = h('input', { type: 'number', min: 1 });
    const fill = () => { last.value = library.find((b) => b.doc_id === book.value)?.pages || ''; };
    book.addEventListener('change', fill); fill();
    const may = h('input', { type: 'checkbox' });
    const pages = h('div', { className: 'tg-list', hidden: true }, h('div', { className: 'two' }, h('label', {}, t('from'), first), h('label', {}, t('to'), last)), h('label', { className: 'pick' }, may, h('span', { textContent: t('may') })));
    let mode = 'own';
    const pick = (value) => h('label', { className: 'pick' }, h('input', { type: 'radio', name: 'mode', checked: value === 'own', on: { change: () => { mode = value; pages.hidden = value !== 'pages'; } } }), h('span', {}, h('b', { textContent: t(value) }), h('small', { textContent: t(value + 'P') })));
    const box = dialog(h('h2', { textContent: t('start') }), h('label', {}, t('pick'), book), h('b', { textContent: t('how') }), pick('own'), pick('pages'), pages, error,
        h('div', { className: 'row' }, button(t('cancel'), () => box.close()), button(t('create'), async () => {
            try { open((await api('POST', '', { doc_id: book.value, mode, first: Number(first.value) || 1, last: Number(last.value) || 0, may_share: may.checked })).id); } catch (err) { error.textContent = err.message; }
        }, 'go')));
}

function open(id) { location.hash = id; }
async function home() {
    document.title = `${t('h')} · Mnfz`;
    const top = h('header', { className: 'tg-top' }, logo('/'), h('span', { className: 'tg-title' }), ...switches(home));
    let got;
    try { got = await api('GET', ''); } catch (err) {
        root.replaceChildren(top, h('main', { className: 'tg-home' }, h('h1', { textContent: err.status === 401 ? t('signin') : t('h') }), h('p', { textContent: err.status === 401 ? t('signinP') : err.message }), h('a', { className: 'tg-btn go', href: '/', textContent: t('open'), style: { 'justify-self': 'start' } })));
        return;
    }
    const start = button(t('start'), () => startDialog(got.library), 'go');
    start.disabled = !got.library.length;
    start.style.justifySelf = 'start';
    root.replaceChildren(top, h('main', { className: 'tg-home' }, h('h1', { textContent: t('h') }), h('p', { textContent: t('p') }), start, got.library.length ? null : h('p', { className: 'tg-sub', textContent: t('noBooks') }),
        h('h2', { textContent: t('mine') }), h('div', { className: 'tg-list' }, ...(got.books.length ? got.books.map((b) => h('a', { className: 'tg-row', href: '#' + b.id }, h('span', { dir: 'auto', textContent: b.title.replace(/\.pdf$/i, '') }, h('small', { textContent: t('people', { n: b.people }) })))) : [h('p', { className: 'tg-sub', textContent: t('none') })]))));
}

async function route() {
    const hash = location.hash.slice(1);
    if (hash.startsWith('join=')) {
        try { const { id } = await api('POST', '/join', { token: hash.slice(5) }); location.replace('#' + id); } catch (err) {
            if (err.status === 401) { home(); return; }
            history.replaceState(null, '', '/together');
            await home();
            root.querySelector('main')?.prepend(h('p', { className: 'tg-error', role: 'alert', textContent: err.message }));
        }
        return;
    }
    if (!hash) { home(); return; }
    const view = MnfzTogether.mount(root, source(hash), { home: '/together', locked: (err) => (err.code === 'BOOK_UNAVAILABLE' ? h('a', { className: 'tg-btn go', href: '/', textContent: t('locked') }) : null),
        tools: ({ relabel }) => [...switches(relabel), button(t('share'), () => peopleDialog(hash))] });
    void view;
}
let shown = null;
window.addEventListener('hashchange', () => { if (shown !== null) location.reload(); });     // one book per page load keeps timers simple
shown = location.hash;
route();
}());
