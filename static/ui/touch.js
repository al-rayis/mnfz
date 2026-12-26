/* Touch: long-press to select words with draggable handles; two-finger zoom around the fingers. */
(function () {
'use strict';
if (!window.MnfzReader) return;
const STR = { en: { note: 'Add note', cancel: 'Cancel', start: 'Selection start', end: 'Selection end' },
    ar: { note: 'أضف ملاحظة', cancel: 'إلغاء', start: 'بداية التحديد', end: 'نهاية التحديد' } };
const t = (k) => STR[document.documentElement.lang === 'ar' ? 'ar' : 'en'][k];
const HOLD = 450, SLOP = 10;
let sel = null, press = null, swallowClick = false;

const wordAt = (x, y) => document.elementsFromPoint(x, y).find((el) => el.matches && el.matches('.word-box[data-page][data-widx]'));
const boxes = (page) => (pageDOM[page] && pageDOM[page].wordBoxes) || [];
const quoteOf = (page, a, b) => pdfPages[page - 1].words.slice(a, b + 1).map((w) => w.text).join(' ').trim();

function clear() {
    if (!sel) return;
    boxes(sel.page).forEach((b) => b && b.classList.remove('hl-red-preview'));
    sel.ui.forEach((n) => n.remove());
    sel = null;
}

function draw() {
    const list = boxes(sel.page);
    const lo = Math.min(sel.a, sel.b), hi = Math.max(sel.a, sel.b);
    list.forEach((b, i) => b && b.classList.toggle('hl-red-preview', i >= lo && i <= hi));
    const wrap = pageDOM[sel.page].wrap;
    const rtlText = (i) => /[\u0591-\u08FF]/.test(pdfPages[sel.page - 1].words[i].text);
    for (const [handle, index, isStart] of [[sel.ui[0], lo, true], [sel.ui[1], hi, false]]) {
        const box = list[index];
        const atLeft = isStart !== rtlText(index);       // the logical start of Arabic words is on the right
        handle.style.left = (parseFloat(box.style.left) + (atLeft ? 0 : parseFloat(box.style.width))) + 'px';
        handle.style.top = (parseFloat(box.style.top) + parseFloat(box.style.height)) + 'px';
        handle.setAttribute('aria-valuetext', pdfPages[sel.page - 1].words[index].text);
        if (!handle.isConnected) wrap.append(handle);
    }
}

/* The finger hides the word it is choosing, so show it above. */
function loupe(x, y, text) {
    let tip = document.getElementById('selLoupe');
    if (!text) { tip?.remove(); return; }
    if (!tip) { tip = document.createElement('div'); tip.id = 'selLoupe'; document.body.append(tip); }
    tip.textContent = text;
    tip.dir = 'auto';
    tip.style.left = Math.max(8, Math.min(window.innerWidth - tip.offsetWidth - 8, x - tip.offsetWidth / 2)) + 'px';
    tip.style.top = Math.max(8, y - 64) + 'px';
}

function setEnd(which, index) {
    if (index < 0 || index >= boxes(sel.page).length) return;
    const lo = Math.min(sel.a, sel.b), hi = Math.max(sel.a, sel.b);
    sel.a = which === 0 ? Math.min(index, hi) : lo;
    sel.b = which === 0 ? hi : Math.max(index, lo);
    draw();
}

function makeHandle(which) {
    const handle = document.createElement('button');
    handle.type = 'button';
    handle.className = 'sel-handle';
    handle.setAttribute('role', 'slider');
    handle.setAttribute('aria-label', t(which ? 'end' : 'start'));
    handle.addEventListener('pointerdown', (e) => {
        e.preventDefault();
        e.stopPropagation();
        try { handle.setPointerCapture(e.pointerId); } catch (_) {}     // a pointer may already be gone
        const move = (ev) => {
            const word = wordAt(ev.clientX, ev.clientY - 18);          // aim just above the finger
            if (!word || Number(word.dataset.page) !== sel.page) return;
            setEnd(which, Number(word.dataset.widx));
            loupe(ev.clientX, ev.clientY, pdfPages[sel.page - 1].words[Number(word.dataset.widx)].text);
        };
        const up = () => { handle.removeEventListener('pointermove', move); handle.removeEventListener('pointerup', up); handle.removeEventListener('pointercancel', up); loupe(); };
        handle.addEventListener('pointermove', move);
        handle.addEventListener('pointerup', up);
        handle.addEventListener('pointercancel', up);
    });
    handle.addEventListener('keydown', (e) => {
        const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
        if (e.key === 'Escape') clear();
        if (!step) return;
        e.preventDefault();
        e.stopPropagation();
        setEnd(which, (which ? Math.max(sel.a, sel.b) : Math.min(sel.a, sel.b)) + step);
    });
    return handle;
}

function begin(page, index) {
    clear();
    const bar = document.createElement('div');
    bar.className = 'reconnect-hint sel-bar';
    const action = (label, run, cls) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'h2-btn ' + cls;
        b.textContent = label;
        b.addEventListener('click', run);
        return b;
    };
    bar.append(action(t('note'), () => {
        const { page: p } = sel, lo = Math.min(sel.a, sel.b), hi = Math.max(sel.a, sel.b);
        clear();
        window.MnfzReader.noteFor(p, lo, hi, quoteOf(p, lo, hi));
    }, 'primary'), action(t('cancel'), clear, ''));
    document.body.append(bar);
    sel = { page, a: index, b: index, ui: [makeHandle(0), makeHandle(1), bar] };
    draw();
    navigator.vibrate?.(10);
}

const points = new Map();
let pinch = null;
viewer.addEventListener('pointerdown', (e) => {
    if (e.pointerType !== 'touch') return;
    points.set(e.pointerId, [e.clientX, e.clientY]);
    if (points.size === 2) {                                        // a second finger: zoom, never select or draw
        clearTimeout(press?.timer);
        press = null;
        _penDrag = null;
        const [a, b] = [...points.values()];
        pinch = { from: Math.hypot(a[0] - b[0], a[1] - b[1]), zoom: window.MnfzReader.stats().zoom, ratio: 1, mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] };
        return;
    }
    const word = e.target.closest('.word-box[data-page][data-widx]');
    if (!word || penModeActive) return;
    press = { x: e.clientX, y: e.clientY, timer: setTimeout(() => {
        press = null;
        swallowClick = true;                                        // lifting the finger must not start playback
        begin(Number(word.dataset.page), Number(word.dataset.widx));
    }, HOLD) };
});
viewer.addEventListener('pointermove', (e) => {
    if (!points.has(e.pointerId)) return;
    points.set(e.pointerId, [e.clientX, e.clientY]);
    if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > SLOP) { clearTimeout(press.timer); press = null; }
    if (pinch && points.size === 2) {
        const [a, b] = [...points.values()];
        pinch.ratio = Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.from;
        pinch.mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    }
});
const release = (e) => {
    points.delete(e.pointerId);
    clearTimeout(press?.timer);
    press = null;
    if (pinch && points.size < 2) {
        const { zoom, ratio, mid } = pinch;
        pinch = null;
        if (Math.abs(ratio - 1) > 0.08) window.MnfzReader.zoomAt(zoom * ratio, mid[0], mid[1]);
    }
};
window.addEventListener('pointerup', release);
window.addEventListener('pointercancel', release);
viewer.addEventListener('click', (e) => { if (swallowClick) { swallowClick = false; e.stopImmediatePropagation(); e.preventDefault(); } }, true);
viewer.addEventListener('contextmenu', (e) => { if (sel || press) e.preventDefault(); });
new MutationObserver(() => { if (!document.body.classList.contains('reader-active')) clear(); })
    .observe(document.body, { attributes: true, attributeFilter: ['class'] });
window.addEventListener('mnfz:account', clear);
window.MnfzTouch = { begin, clear };
}());
