/* Arabic for screens built before the app had one place for strings, and plain words for Mnjm codes.
 * Matches whole interface strings only; book, note, chat and title text is never touched. */
(function () {
'use strict';
const AR = {
    'Account': 'الحساب', 'Active layer opacity': 'شفافية الطبقة النشطة', 'Audio progress': 'تقدّم الصوت', 'Base PDF layer': 'طبقة PDF الأصلية',
    'By Layer': 'حسب الطبقة', 'By Lens': 'حسب المنظور', 'By Page': 'حسب الصفحة', 'Clear chat': 'مسح المحادثة', 'Close': 'إغلاق',
    'Close Layers': 'إغلاق الطبقات', 'Close Study Buddy': 'إغلاق رفيق الدراسة', 'Collapse / expand': 'طيّ / توسيع', 'Collapse Layers': 'طيّ الطبقات',
    'Continue with Google': 'المتابعة باستخدام Google', 'Current Page': 'الصفحة الحالية', 'Document Layers': 'طبقات المستند',
    'Expand / collapse player': 'توسيع / طيّ المشغّل', 'Expand or collapse player': 'توسيع أو طيّ المشغّل', 'Export SVG': 'تصدير SVG',
    'Google sign-in only. No passwords stored': 'الدخول عبر Google فقط، ولا نخزّن كلمات مرور', 'Group notes by': 'تجميع الملاحظات حسب',
    'Help': 'المساعدة', 'Hide layer': 'إخفاء الطبقة', 'Show layer': 'إظهار الطبقة', 'Hide panel': 'إخفاء اللوحة',
    'Hold & slide or hover: Up (Pen) · Down (Note) · Left (Mark) · Right (Layers)': 'اضغط واسحب: أعلى (قلم) · أسفل (ملاحظة) · يسار (تظليل) · يمين (طبقات)',
    'Input Level': 'مستوى الصوت الداخل', 'Language': 'اللغة', 'Larger text': 'تكبير الخط', 'Smaller text': 'تصغير الخط',
    'Locked base layer': 'الطبقة الأصلية مقفلة', 'Menu': 'القائمة', 'Mnfz Agent': 'مساعد منفذ', 'Move layer down': 'تحريك الطبقة لأسفل',
    'Move layer up': 'تحريك الطبقة لأعلى', 'New session': 'جلسة جديدة', 'Notes Mind Map': 'خريطة الملاحظات', 'Open active book': 'فتح الكتاب الحالي',
    'Privacy': 'الخصوصية', 'Privacy, Terms & Help': 'الخصوصية والشروط والمساعدة', 'Terms': 'الشروط', 'Quick Tools Dial': 'قرص الأدوات السريعة',
    'Read everything (literal)': 'قراءة كل شيء حرفيًا', 'Reading Setup': 'إعداد القراءة', 'Reading Statistics': 'إحصاءات القراءة',
    'Reading Voice': 'صوت القراءة', 'Record a voice note (N)': 'تسجيل ملاحظة صوتية (N)', 'Reset': 'إعادة ضبط', 'Reset stats': 'تصفير الإحصاءات',
    'Restore all on page': 'استعادة كل ما في الصفحة', 'Sign in to sync your library and reading progress across devices': 'سجّل الدخول لمزامنة مكتبتك وتقدّم القراءة بين أجهزتك',
    'Skipped Text on This Page': 'النص المتجاوَز في هذه الصفحة', 'Study Buddy': 'رفيق الدراسة', 'Switch offline model or AI provider': 'تغيير النموذج المحلي أو مزوّد الذكاء الاصطناعي',
    'Transcript text size': 'حجم نص القراءة', 'Volume': 'مستوى الصوت', 'Your personal reading progress saved in this browser': 'تقدّم قراءتك محفوظ في هذا المتصفح',
    'Zoom in': 'تكبير', 'Zoom out': 'تصغير',
};
/* Mnjm categories and relations are codes in the data; readers see words. [English, Arabic] */
const WORDS = {
    Document: ['Document', 'مستند'], Concept: ['Concept', 'مفهوم'], Claim: ['Claim', 'ادّعاء'], Evidence: ['Evidence', 'دليل'],
    Method: ['Method', 'منهج'], Question: ['Question', 'سؤال'], Note: ['Note', 'ملاحظة'], DEFINES: ['defines', 'يُعرّف'],
    SUPPORTS: ['supports', 'يدعم'], CONTRADICTS: ['contradicts', 'يناقض'], EXTENDS: ['extends', 'يوسّع'],
    USES_METHOD: ['uses method', 'يستخدم منهج'], ANSWERS: ['answers', 'يجيب عن'], CRITIQUES: ['critiques', 'ينقد'], MENTIONED_IN: ['mentioned in', 'مذكور في'],
};
const SKIP = '.page-wrap, .note-card, #noteSheet, .sb-msg, textarea, [dir="auto"], script, style';
const ATTRS = ['title', 'aria-label', 'placeholder'];
const arabic = () => document.documentElement.lang === 'ar';
const done = new WeakMap();          // node -> { attribute or "text": [original, shown] }

function target(value, el) {
    const key = value.trim();
    if (WORDS[key] && el.closest('#kgModalOverlay')) return value.replace(key, WORDS[key][arabic() ? 1 : 0]);
    return arabic() && Object.hasOwn(AR, key) ? value.replace(key, AR[key]) : null;
}
function apply(node, slot, current, el, write) {
    const record = done.get(node) || {};
    const known = record[slot];
    const original = known && known[1] === current ? known[0] : current;      // ours to redo if nothing else changed it
    const next = target(original, el) ?? original;
    if (next !== current) {
        if (el.tagName === 'OPTION' && !el.hasAttribute('value')) el.setAttribute('value', el.value);
        write(next);
    }
    if (next !== original) done.set(node, { ...record, [slot]: [original, next] });
}
function element(el) {
    for (const name of ATTRS) if (el.hasAttribute(name)) apply(el, name, el.getAttribute(name), el, (v) => el.setAttribute(name, v));
}
function textNode(node) {
    const el = node.parentElement;
    if (el && node.nodeValue.trim() && !el.closest(SKIP)) apply(node, 'text', node.nodeValue, el, (v) => { node.nodeValue = v; });
}
function scan(root) {
    if (root.nodeType === 3) return textNode(root);
    if (root.nodeType !== 1 || root.closest('.page-wrap, .word-layer, script, style')) return;
    if (ATTRS.some((a) => root.hasAttribute(a))) element(root);
    root.querySelectorAll('[title],[aria-label],[placeholder]').forEach((el) => { if (!el.closest('.page-wrap')) element(el); });
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) textNode(n);
}
new MutationObserver((changes) => {
    for (const change of changes) {
        if (change.type === 'childList') change.addedNodes.forEach(scan);
        else if (change.type === 'characterData') textNode(change.target);
        else if (!change.target.closest('.page-wrap')) element(change.target);
    }
}).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
new MutationObserver(() => scan(document.body)).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
scan(document.body);
}());
