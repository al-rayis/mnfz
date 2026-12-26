/* Mnjm: sources for each idea, and the reader's verify / hide / dismiss. Relations read as words. */
(function () {
'use strict';
const STR = {
    en: { sources: 'Sources', none: 'No source recorded.', gone: 'Source book is no longer in your library.', page: 'p. {p}', by: 'from {a}',
        verify: 'Verify', hide: 'Hide', dismiss: 'Dismiss', restore: 'Restore', put: 'Hidden and dismissed ideas', links: 'Connections',
        verified: 'Verified', suggested: 'Suggested', other: 'Other names', failed: 'That did not save. Try again.',
        SUPPORTS: 'supports', CONTRADICTS: 'contradicts', EXTENDS: 'extends', DEFINES: 'defines', CITES: 'cites', PART_OF: 'is part of',
        RELATES_TO: 'relates to', USES: 'uses', EVIDENCE_FOR: 'is evidence for', ANSWERS: 'answers', EXPLAINS: 'explains' },
    ar: { sources: 'المصادر', none: 'لا يوجد مصدر مسجل.', gone: 'كتاب المصدر لم يعد في مكتبتك.', page: 'ص {p}', by: 'من {a}',
        verify: 'تحقّق', hide: 'إخفاء', dismiss: 'تجاهل', restore: 'استعادة', put: 'الأفكار المخفية والمتجاهلة', links: 'الروابط',
        verified: 'تم التحقق', suggested: 'مقترح', other: 'أسماء أخرى', failed: 'لم يتم الحفظ. حاول مرة أخرى.',
        SUPPORTS: 'يدعم', CONTRADICTS: 'يناقض', EXTENDS: 'يوسّع', DEFINES: 'يعرّف', CITES: 'يستشهد بـ', PART_OF: 'جزء من',
        RELATES_TO: 'يرتبط بـ', USES: 'يستخدم', EVIDENCE_FOR: 'دليل على', ANSWERS: 'يجيب عن', EXPLAINS: 'يشرح' },
};
const t = (k, v) => (STR[document.documentElement.lang === 'ar' ? 'ar' : 'en'][k] || String(k).toLowerCase().replace(/_/g, ' '))
    .replace(/\{(\w)\}/g, (_, n) => v[n]);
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
const btn = (label, run) => h('button', { type: 'button', className: 'm3-btn tonal sm', textContent: label, on: { click: run } });
const get = async (url) => {
    const res = await fetch(url, { credentials: 'same-origin' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
};

async function review(kind, id, action) {
    const res = await fetch(`/user/mnjm/${kind}/${encodeURIComponent(id)}/review`, {
        method: 'POST', credentials: 'same-origin', headers: _workspaceHeaders(), body: JSON.stringify({ action }) });
    if (!res.ok) { setStatus(t('failed'), 'err'); return; }
    if (action === 'dismiss' || action === 'hide') { if (_kgSelectedId === id) _kgSelectedId = ''; }
    _kgBrief = null;
    await refreshKgData();
}

function sourceRow(s) {
    const box = h('div', { className: 'mj-row' });
    if (s.quote) box.append(h('q', { textContent: s.quote, dir: 'auto' }));
    box.append(h('span', { className: 'mj-meta', textContent: [t('by', { a: s.author }), s.title, t('page', { p: s.page })].filter(Boolean).join(' · '), dir: 'auto' }));
    if (s.available) box.append(btn(t('page', { p: s.page }), () => { closeKgModal(); openDocAtDeepLink(s.doc_id, s.page); }));
    else box.append(h('span', { className: 'mj-meta', textContent: t('gone') }));
    return box;
}

async function decorate() {
    const body = document.getElementById('kgModalBody');
    if (!body || _kgActiveTab !== 'graph' || !isSignedIn() || isDesktop) return;
    const ents = _kgData.entities || [];
    const chosen = ents.find((e) => e.id === _kgSelectedId);
    const anchor = body.querySelector('[onclick^="deleteKgEntityById"]');
    if (chosen && anchor) {
        const panel = anchor.closest('.space-panel');
        const names = Object.fromEntries(ents.map((e) => [e.id, e.name]));
        const links = (_kgData.edges || []).filter((e) => e.from_id === chosen.id || e.to_id === chosen.id);
        // replace the raw connection rows with worded, reviewable ones
        [...panel.children].filter((c) => c.querySelector && c.textContent.includes('—') && c.querySelector('strong') && c !== panel.firstElementChild).forEach((c) => { if (c.textContent.includes('→')) c.remove(); });
        const actions = h('div', { className: 'mj-actions' }, h('span', { className: 'mj-meta', textContent: chosen.status === 'verified' ? t('verified') : t('suggested') }),
            btn(t('hide'), () => review('ideas', chosen.id, 'hide')), btn(t('dismiss'), () => review('ideas', chosen.id, 'dismiss')));
        const sources = h('div', { className: 'mj-list', id: 'mjSources' }, h('strong', { textContent: t('sources') }));
        const linkList = links.length ? h('div', { className: 'mj-list', id: 'mjLinks' }, h('strong', { textContent: t('links') }), ...links.map((e) => h('div', { className: 'mj-row' },
            h('span', { textContent: `${names[e.from_id] || ''} ${t(e.relation)} ${names[e.to_id] || ''}`, dir: 'auto' }),
            h('span', { className: 'mj-meta', textContent: `${e.status === 'verified' ? t('verified') : t('suggested')} · ${t('by', { a: e.source_agent })}` }),
            h('div', { className: 'mj-actions' }, e.status === 'verified' ? null : btn(t('verify'), () => review('connections', e.id, 'verify')),
                btn(t('dismiss'), () => review('connections', e.id, 'dismiss')))))) : null;
        panel.append(actions, sources, ...(linkList ? [linkList] : []));
        try {
            const data = await get(`/user/mnjm/ideas/${encodeURIComponent(chosen.id)}/sources`);
            sources.append(...(data.sources.length ? data.sources.map(sourceRow) : [h('span', { className: 'mj-meta', textContent: t('none') })]));
        } catch (_) { sources.append(h('span', { className: 'mj-meta', textContent: t('failed') })); }
    }
    try {
        const put = (await get('/user/mnjm/hidden')).ideas;
        body.querySelector('#mjHidden')?.remove();
        if (put.length) body.append(h('details', { className: 'mj-list', id: 'mjHidden' }, h('summary', { textContent: `${t('put')} (${put.length})` }),
            ...put.map((i) => h('div', { className: 'mj-actions' }, h('span', { textContent: i.name, dir: 'auto' }), btn(t('restore'), () => review('ideas', i.id, 'restore'))))));
    } catch (_) {}
}

const base = window.renderKgModal;
window.renderKgModal = function () { base.apply(this, arguments); decorate(); };
}());
