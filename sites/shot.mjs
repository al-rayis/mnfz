import { createRequire } from 'node:module'; import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
const { chromium } = createRequire('/opt/node22/lib/node_modules/')('playwright');
const mime={'.html':'text/html','.css':'text/css','.js':'text/javascript','.png':'image/png','.svg':'image/svg+xml','.woff2':'font/woff2'};
const srv=(d,p)=>http.createServer((q,r)=>{let f=path.join(d,decodeURIComponent(q.url.split('?')[0]));if(f.endsWith('/'))f+='index.html';if(!fs.existsSync(f)){r.statusCode=404;f=d+'/404.html'}r.setHeader('content-type',mime[path.extname(f)]||'text/plain');r.end(fs.readFileSync(f))}).listen(p);
const S=[srv('tech/public',9101),srv('org/public',9102)]; const b=await chromium.launch(); fs.mkdirSync('/tmp/shots',{recursive:true});
const slugs={9101:['','services/','products/','research/','about/','contact/','privacy/','404.html'],9102:['','work/','mission/','contact/','privacy/','404.html']};
const jobs=[];for(const port of [9101,9102])for(const l of ['','ar/'])for(const s of slugs[port])for(const w of [1920,1440,768,390,320])jobs.push(async()=>{const p=await b.newPage({viewport:{width:w,height:900}});const errs=[];p.on('pageerror',e=>errs.push(e.message));p.on('response',r=>{if(r.status()>=400)errs.push(r.url())});await p.goto(`http://localhost:${port}/${l}${s}`);await p.evaluate(()=>document.fonts.ready);
const bad=await p.evaluate(()=>{const W=innerWidth,o=[];if(document.documentElement.scrollWidth>W)o.push('scroll '+document.documentElement.scrollWidth);for(const e of document.querySelectorAll('main *:not(svg *),header *,footer *')){const r=e.getBoundingClientRect();if(r.width&&(r.right>W+1||r.left<-1)&&!e.classList.contains('skip'))o.push(e.tagName+'.'+e.className)}return o.slice(0,4)});
for(const a of await p.$$eval('a[href^="/"]',x=>x.map(a=>a.getAttribute('href')))){const f=(port==9101?'tech':'org')+'/public'+a+'index.html';if(!fs.existsSync(f))errs.push('dead '+a)}
if(bad.length||errs.length)console.log(port,l+s,w,bad,errs);
if(w==1920||w==1440||w==390)await p.screenshot({path:`/tmp/shots/${port}-${(l+s).replace(/\W/g,'_')||'home'}-${w}.png`,fullPage:true});await p.close()});
const n=jobs.length;await Promise.all([1,2,3,4].map(async()=>{while(jobs.length)await jobs.shift()()}));
await b.close();S.forEach(s=>s.close());console.log('done',n,'page views')
