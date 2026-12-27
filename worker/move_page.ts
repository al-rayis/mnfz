// The reader moved from mnfz.tech to mnfz.app. A browser keeps some of a reader's things under the
// address they were made at (reading stats, memos, drawings and books not yet saved to an account),
// so an old link stops here once and offers to bring them along. Nothing passes through a server:
// the old page hands the data to the new page inside the same browser, and the old copy stays.

const KEYS = String.raw`/^(mnfz|simpletts)/`;
const LIBRARY = `const DB='simpletts-library-v1',STORES=['pdfMeta','pdfBlob'];
const openDb=()=>new Promise((ok)=>{let r;try{r=indexedDB.open(DB,1)}catch(_){return ok(null)}
r.onupgradeneeded=()=>STORES.forEach((s)=>{if(!r.result.objectStoreNames.contains(s))r.result.createObjectStore(s,{keyPath:'id'})});
r.onsuccess=()=>ok(r.result);r.onerror=()=>ok(null)});
const all=(db,s)=>new Promise((ok)=>{if(!db)return ok([]);const q=db.transaction(s,'readonly').objectStore(s).getAll();
q.onsuccess=()=>ok(q.result||[]);q.onerror=()=>ok([])});`;

const HEADERS = {
  "Content-Type": "text/html; charset=utf-8",
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
  "X-Robots-Tag": "noindex",
  "Content-Security-Policy":
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
};

const page = (body: string, script: string) =>
  new Response(
    `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mnfz</title><style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#F6F5F1;color:#1F1F1F;font:17px/1.6 system-ui,sans-serif}
main{box-sizing:border-box;width:min(100%,30rem);padding:2rem 1.5rem;text-align:start}
h1{font-size:1.5rem;line-height:1.3;margin:0 0 .75rem}p{margin:0 0 1.25rem}
button,a.plain{font:inherit;cursor:pointer}button{border:0;border-radius:999px;background:#0B57D0;color:#fff;padding:.75rem 1.5rem;font-weight:600}
button:focus-visible,a:focus-visible{outline:3px solid #0B57D0;outline-offset:3px}a.plain{display:inline-block;margin-top:1rem;color:#0B57D0}
html[lang=en] [data-l=ar],html[lang=ar] [data-l=en],[hidden]{display:none!important}
@media(prefers-color-scheme:dark){body{background:#131314;color:#E3E3E3}button{background:#8AB4F8;color:#062E6F}a.plain{color:#8AB4F8}}
</style></head><body><main>${body}</main><script>
(()=>{let l='';try{l=localStorage.getItem('mnfz-ui-lang')||''}catch(_){}
if(!l)l=(navigator.language||'').startsWith('ar')?'ar':'en';
if(l==='ar'){document.documentElement.lang='ar';document.documentElement.dir='rtl'}})();
${script}
</script></body></html>`,
    { headers: HEADERS },
  );

const both = (en: string, ar: string) => `<span data-l="en">${en}</span><span data-l="ar">${ar}</span>`;

/** On the old address: go straight on, unless this browser holds something worth bringing. */
export function leavingPage(home: string, target: string): Response {
  const js = (v: string) => JSON.stringify(v).replace(/</g, "\\u003c");
  return page(
    `<div id="ask" hidden><h1>${both("Mnfz has moved to mnfz.app", "انتقل منفذ إلى mnfz.app")}</h1>
<p>${both("This browser has books, notes or reading history saved at the old address. Bring them with you, then sign in again if you use an account.",
      "في هذا المتصفح كتب أو ملاحظات أو سجل قراءة محفوظة على العنوان القديم. انقلها معك، ثم سجّل الدخول من جديد إن كان لديك حساب.")}</p>
<button id="go">${both("Bring them to mnfz.app", "انقلها إلى mnfz.app")}</button><br>
<a class="plain" id="skip" href="#">${both("Continue without them", "المتابعة بدونها")}</a></div>
<div id="done" hidden><h1>${both("Your things are on mnfz.app", "أصبحت أغراضك على mnfz.app")}</h1>
<p>${both("Mnfz is open in the other tab. You can close this one.", "منفذ مفتوح في علامة التبويب الأخرى. يمكنك إغلاق هذه.")}</p></div>`,
    `(async()=>{const HOME=${js(home)},TO=${js(target)};${LIBRARY}
const $=(i)=>document.getElementById(i),leave=()=>location.replace(HOME+TO);
const SMALL=['mnfz_user','mnfz_token','mnfz-ui-lang','mnfz-m3-theme','mnfz-paper','mnfz-menu-expanded','mnfz-moved','mnfz-follow-until'];
const local={};let books=[],db=null;
try{for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);
if(${KEYS}.test(k)&&!['mnfz_user','mnfz_token','mnfz-moved','mnfz-follow-until'].includes(k))local[k]=localStorage.getItem(k)}
if(localStorage.getItem('mnfz-moved')==='1')return leave();
db=await openDb();books=await all(db,'pdfMeta')}catch(_){return leave()}
const worth=books.length||Object.keys(local).some((k)=>!SMALL.includes(k)&&local[k]&&!['[]','{}','null'].includes(local[k]));
if(!worth)return leave();
$('skip').href=HOME+TO;$('ask').hidden=false;
let tab=null;
$('go').onclick=()=>{tab=window.open(HOME+'/move','_blank')};
addEventListener('message',async(e)=>{if(e.origin!==HOME||!tab||e.source!==tab)return;
if(e.data==='mnfz-ready')tab.postMessage({mnfzMove:1,to:TO,local,meta:books,blobs:await all(db,'pdfBlob')},HOME);
if(e.data==='mnfz-stored'){try{localStorage.setItem('mnfz-moved','1')}catch(_){}
$('ask').hidden=true;$('done').hidden=false}});
})();`,
  );
}

/** On the new address: accept the hand-over from the old one only, and never replace anything newer. */
export function arrivingPage(former: string): Response {
  return page(
    `<h1>${both("Bringing your things to mnfz.app", "ننقل أغراضك إلى mnfz.app")}</h1>
<p id="busy">${both("Keep both tabs open for a moment.", "أبقِ علامتَي التبويب مفتوحتين لحظة.")}</p>
<p id="failed" role="alert" hidden>${both("Not everything could be saved in this browser. Your old copy is still at mnfz.tech.",
      "تعذّر حفظ كل شيء في هذا المتصفح. نسختك القديمة ما زالت على mnfz.tech.")} <a class="plain" href="/">${both("Open Mnfz", "افتح منفذ")}</a></p>`,
    `(()=>{const OLD=${JSON.stringify(former)};${LIBRARY}
if(!window.opener)return location.replace('/');
addEventListener('message',async(e)=>{if(e.origin!==OLD||e.source!==window.opener||!e.data||e.data.mnfzMove!==1)return;
const d=e.data;let to='/';
try{const u=new URL(String(d.to||'/'),location.origin);if(u.origin===location.origin)to=u.pathname+u.search}catch(_){}
try{for(const[k,v]of Object.entries(d.local||{}))if(${KEYS}.test(k)&&typeof v==='string'&&localStorage.getItem(k)===null)localStorage.setItem(k,v);
const db=await openDb();if(!db)throw new Error('no storage');
const have=new Set((await all(db,'pdfMeta')).map((m)=>m.id));
await new Promise((ok,no)=>{const tx=db.transaction(STORES,'readwrite');
for(const m of d.meta||[])if(m&&m.id&&!have.has(m.id))tx.objectStore('pdfMeta').put(m);
for(const b of d.blobs||[])if(b&&b.id&&!have.has(b.id))tx.objectStore('pdfBlob').put(b);
tx.oncomplete=ok;tx.onerror=tx.onabort=()=>no(tx.error)});
window.opener.postMessage('mnfz-stored',OLD);location.replace(to)
}catch(_){document.getElementById('busy').hidden=true;document.getElementById('failed').hidden=false}});
window.opener.postMessage('mnfz-ready',OLD)})();`,
  );
}
