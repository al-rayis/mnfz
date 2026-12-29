"""Bilingual approval pages: account shown, nothing approved by GET, no third-party assets."""
from __future__ import annotations

import html

HEADERS = {
    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex, nofollow",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
}

T = {
    "en": {
        "title": "Connect an Assistant", "asks": "wants to connect to your Mnfz library.",
        "named": "This name is what the assistant calls itself. Mnfz has not verified it.",
        "account": "Signed in as", "switch": "Switch account", "dest": "Sends you back to",
        "code": "Check that this code matches the one your assistant showed you. Refuse a code you did not ask for.",
        "books": "Books it can use", "none_books": "Your library has no saved books yet. Upload one in Mnfz, then try again.",
        "spaces": "Workspaces (only the books in them today)",
        "perms": "Permissions", "books:read": "Read selected books", "notes:read": "Read my notes",
        "annotations:suggest": "Suggest notes and highlights", "mnjm:read": "Read Mnjm",
        "mnjm:suggest": "Suggest ideas", "pdf:add": "Add PDFs",
        "expires": "Access ends after 7 days. You can disconnect at any time.",
        "allow": "Allow", "deny": "Deny", "signin_h": "Sign in to continue",
        "signin": "Sign in with Google to choose what this assistant may see. Nothing is shared before you press Allow.",
        "signin_btn": "Sign in in Mnfz", "approved_h": "Approved. Return to your assistant.",
        "approved": "It shows as connected once the assistant completes its first check.",
        "denied_h": "Not connected", "denied": "No access was granted.", "open": "Open Mnfz",
        "error_h": "This request cannot be used", "pick": "Choose at least one book or workspace.",
        "enter_h": "Enter your pairing code", "enter": "Continue",
        "together": "Or let it into a shared book only",
        "together_p": "It sees that book, everyone's notes in it, and can answer there. It sees nothing else of yours. "
                      "Everyone in the book sees what it writes.",
        "together_btn": "Allow this shared book only", "bad_code": "That code was not found or has expired.",
    },
    "ar": {
        "title": "ربط مساعد", "asks": "يطلب الاتصال بمكتبتك في منفذ.",
        "named": "هذا الاسم هو ما يسمي به المساعد نفسه، ولم يتحقق منفذ منه.",
        "account": "الحساب المسجَّل", "switch": "تبديل الحساب", "dest": "ستعود إلى",
        "code": "تأكد من أن الرمز يطابق ما أظهره لك المساعد. ارفض أي رمز لم تطلبه.",
        "books": "الكتب المسموح بها", "none_books": "لا توجد كتب محفوظة بعد. ارفع كتابًا في منفذ ثم أعد المحاولة.",
        "spaces": "مساحات العمل (الكتب الموجودة فيها اليوم فقط)",
        "perms": "الأذونات", "books:read": "قراءة الكتب المحددة", "notes:read": "قراءة ملاحظاتي",
        "annotations:suggest": "اقتراح ملاحظات وتظليل", "mnjm:read": "قراءة منجم",
        "mnjm:suggest": "اقتراح أفكار", "pdf:add": "إضافة ملفات PDF",
        "expires": "ينتهي الوصول بعد 7 أيام، ويمكنك قطع الاتصال في أي وقت.",
        "allow": "سماح", "deny": "رفض", "signin_h": "سجّل الدخول للمتابعة",
        "signin": "سجّل الدخول بحساب Google لتحديد ما يراه المساعد. لا يُشارك شيء قبل الضغط على «سماح».",
        "signin_btn": "تسجيل الدخول في منفذ", "approved_h": "تمت الموافقة. عُد إلى المساعد.",
        "approved": "سيظهر متصلًا بعد أن يُكمل المساعد أول تحقق.",
        "denied_h": "لم يتم الربط", "denied": "لم يُمنح أي وصول.", "open": "فتح منفذ",
        "error_h": "لا يمكن استخدام هذا الطلب", "pick": "اختر كتابًا أو مساحة عمل واحدة على الأقل.",
        "enter_h": "أدخل رمز الربط", "enter": "متابعة",
        "together": "أو أدخله إلى كتاب مشترك فقط",
        "together_p": "يرى ذلك الكتاب وملاحظات الجميع فيه، ويمكنه الرد هناك. لا يرى أي شيء آخر يخصك. كل من في الكتاب يرى ما يكتبه.",
        "together_btn": "السماح بهذا الكتاب المشترك فقط", "bad_code": "الرمز غير موجود أو انتهت صلاحيته.",
    },
}

CSS = """:root{color-scheme:light dark;--bg:#F6F5F1;--card:#FFFEFA;--ink:#1F1F1F;--sub:#50534F;--line:#E0DDD5;--act:#0B57D0;--on:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#131314;--card:#1E1F20;--ink:#E3E3E3;--sub:#C4C7C5;--line:#3A3B3D;--act:#8AB4F8;--on:#08203F}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;padding:16px}
main{max-width:460px;margin:4vh auto;background:var(--card);border:1px solid var(--line);border-radius:20px;padding:22px}
h1{font-size:20px;line-height:1.35;margin:0 0 6px}p{margin:8px 0;color:var(--sub)}bdi{color:var(--ink);font-weight:600}
fieldset{border:1px solid var(--line);border-radius:12px;margin:14px 0;padding:8px 12px;max-height:220px;overflow:auto}
legend{font-weight:600;padding:0 6px}label{display:flex;gap:10px;align-items:center;min-height:44px}
input[type=checkbox]{width:20px;height:20px;flex:none}label span{overflow-wrap:anywhere}
.row{display:flex;gap:12px;flex-wrap:wrap;margin-top:16px}button,a.btn{flex:1;min-height:48px;border-radius:24px;border:1px solid var(--line);
background:transparent;color:var(--ink);font:600 15px/1 inherit;display:inline-flex;align-items:center;justify-content:center;padding:0 18px;text-decoration:none;cursor:pointer}
button.go,a.go{background:var(--act);border-color:var(--act);color:var(--on)}
.code{font:700 26px/1.2 ui-monospace,monospace;letter-spacing:.1em;text-align:center;direction:ltr;margin:12px 0}
.warn{color:#B42318}input[type=text]{width:100%;min-height:48px;border-radius:12px;border:1px solid var(--line);padding:0 12px;font-size:16px;background:transparent;color:var(--ink)}
:focus-visible{outline:2px solid var(--act);outline-offset:2px}"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def page(lang: str, body: str) -> str:
    direction = "rtl" if lang == "ar" else "ltr"
    other = "en" if lang == "ar" else "ar"
    return (f'<!doctype html><html lang="{lang}" dir="{direction}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{T[lang]["title"]} · Mnfz</title><style>{CSS}</style></head><body><main>{body}</main></body></html>')


def message(lang: str, heading: str, text: str = "") -> str:
    t = T[lang]
    return page(lang, f'<h1>{t[heading]}</h1><p>{esc(t.get(text, text))}</p>'
                      f'<div class="row"><a class="btn go" href="/">{t["open"]}</a></div>')


def sign_in(lang: str, handle: str) -> str:
    t = T[lang]
    return page(lang, f'<h1>{t["signin_h"]}</h1><p>{t["signin"]}</p>'
                      f'<div class="row"><a class="btn go" href="/?return={esc(handle)}">{t["signin_btn"]}</a></div>')


def enter_code(lang: str, code: str) -> str:
    t = T[lang]
    warn = f'<p class="warn" role="alert">{t["bad_code"]}</p>' if code else ""
    return page(lang, f'<h1>{t["enter_h"]}</h1>{warn}<form method="get" action="/pair">'
                      f'<input type="text" name="code" dir="ltr" autocomplete="off" aria-label="{t["enter_h"]}" required>'
                      f'<div class="row"><button class="go">{t["enter"]}</button></div></form>')


def consent(lang: str, *, handle: str, csrf: str, name: str, email: str, scopes: list[str], books: dict[str, str],
            spaces: list[dict], destination: str = "", user_code: str = "", error: str = "", together: list[dict] = ()) -> str:
    t = T[lang]
    head = f'<h1>{t["title"]}</h1><p><bdi>{esc(name)}</bdi> {t["asks"]}</p><p>{t["named"]}</p>'
    if user_code:
        head += f'<div class="code">{esc(user_code)}</div><p>{t["code"]}</p>'
    if destination:
        head += f'<p>{t["dest"]}: <bdi dir="ltr">{esc(destination)}</bdi></p>'
    head += (f'<p>{t["account"]}: <bdi dir="ltr">{esc(email)}</bdi> · '
             f'<a href="/?return={esc(handle)}&amp;switch=1">{t["switch"]}</a></p>')
    if error:
        head += f'<p class="warn" role="alert">{esc(t[error])}</p>'
    if books:
        items = "".join(
            f'<label><input type="checkbox" name="doc" value="{esc(doc)}"{" checked" if n == 0 else ""}>'
            f'<span dir="auto">{esc(title or doc[:10])}</span></label>' for n, (doc, title) in enumerate(books.items()))
        library = f'<fieldset><legend>{t["books"]}</legend>{items}</fieldset>'
    else:
        library = f'<p class="warn">{t["none_books"]}</p>'
    if spaces:
        library += f'<fieldset><legend>{t["spaces"]}</legend>' + "".join(
            f'<label><input type="checkbox" name="space" value="{esc(s["id"])}"><span dir="auto">{esc(s["name"])}</span></label>'
            for s in spaces) + "</fieldset>"
    switches = "".join(
        f'<label><input type="checkbox" name="scope" value="{s}"{" checked" if s == "books:read" else ""}>'
        f'<span>{t[s]}</span></label>' for s in scopes)
    return page(lang, f'{head}<form method="post" action="/approve">'
                      f'<input type="hidden" name="request" value="{esc(handle)}">'
                      f'<input type="hidden" name="csrf" value="{esc(csrf)}">{library}'
                      f'<fieldset><legend>{t["perms"]}</legend>{switches}</fieldset><p>{t["expires"]}</p>'
                      f'<div class="row"><button name="decision" value="deny">{t["deny"]}</button>'
                      f'<button class="go" name="decision" value="allow">{t["allow"]}</button></div></form>'
                      + _shared_form(t, handle, csrf, together))


def _shared_form(t: dict, handle: str, csrf: str, books: list[dict]) -> str:
    """A form of its own, so one approval can never open both a library and a shared book."""
    if not books:
        return ""
    items = "".join(f'<label><input type="checkbox" name="together" value="{esc(b["id"])}">'
                    f'<span dir="auto">{esc(b["title"])}</span></label>' for b in books)
    return (f'<form method="post" action="/approve"><input type="hidden" name="only" value="together">'
            f'<input type="hidden" name="request" value="{esc(handle)}"><input type="hidden" name="csrf" value="{esc(csrf)}">'
            f'<fieldset><legend>{t["together"]}</legend>{items}</fieldset><p>{t["together_p"]}</p><div class="row">'
            f'<button name="decision" value="allow">{t["together_btn"]}</button></div></form>')
