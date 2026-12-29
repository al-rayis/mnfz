// The front of Mnfz on an ordinary server. It runs the same code that Cloudflare runs today
// (worker/modal_proxy.ts and sites/contact.mjs), so addresses behave the same in both places.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import nodemailer from 'nodemailer';
import reader from './worker/modal_proxy.ts';
import contact from './sites/contact.mjs';

const { READER_ORIGIN = 'http://app:8001', CONTACT_TO, SMTP_URL, MAIL_FROM, PORT = 8080 } = process.env;
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.png': 'image/png', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8', '.xml': 'application/xml' };

// Node needs to be told that a streamed upload is one-way. Workers does not.
const nodeFetch = globalThis.fetch;
globalThis.fetch = (url, init = {}) => nodeFetch(url, init.body ? { ...init, duplex: 'half' } : init);

/** Serves a built site the way Cloudflare's static assets do: _redirects, _headers and 404.html. */
function assets(root) {
  const read = (f) => (fs.existsSync(path.join(root, f)) ? fs.readFileSync(path.join(root, f), 'utf8').split('\n') : []);
  const match = (rule, p) => (rule.endsWith('/*') ? p.startsWith(rule.slice(0, -1)) : p === rule);
  const redirects = read('_redirects').filter(Boolean).map((l) => l.split(/\s+/));
  const headers = [];
  for (const l of read('_headers')) {
    if (l.startsWith('/')) headers.push([l.trim(), []]);
    else if (l.trim()) headers.at(-1)[1].push(l.trim().split(/:\s*(.*)/s).slice(0, 2));
  }
  const isFile = (f) => fs.statSync(f, { throwIfNoEntry: false })?.isFile();
  return {
    async fetch(request) {
      if (!['GET', 'HEAD'].includes(request.method)) return new Response('Method not allowed', { status: 405, headers: { Allow: 'GET, HEAD' } });
      const url = new URL(request.url);
      let p;
      try { p = decodeURIComponent(url.pathname); } catch { return new Response('Bad request', { status: 400 }); }
      const go = (to, status) => new Response(null, { status, headers: { Location: to + url.search } });
      const moved = redirects.find(([from]) => match(from, p));
      if (moved) return go(moved[1], Number(moved[2]));

      let file = path.join(root, p), status = 200;
      if (p.includes('\0') || /(^|\/)[._]/.test(p) || !file.startsWith(root)) file = '';
      else if (p.endsWith('/index.html')) return go(url.pathname.slice(0, -10), 307);
      else if (p.endsWith('/')) file = path.join(file, 'index.html');
      else if (!isFile(file) && isFile(path.join(file, 'index.html'))) return go(url.pathname.replace(/^\/+/, '/') + '/', 307);
      if (!file || !isFile(file)) { file = path.join(root, p.startsWith('/ar/') ? 'ar/404.html' : '404.html'); status = 404; }

      const h = new Headers({ 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream', 'Cache-Control': 'public, max-age=0, must-revalidate' });
      for (const [rule, list] of headers) if (match(rule, p)) for (const [k, v] of list) h.set(k, v);
      return new Response(fs.readFileSync(file), { status, headers: h });
    },
  };
}

/** Allows `limit` calls a minute for each key, like the Cloudflare limits in the wrangler.jsonc files. */
function perMinute(limit) {
  let seen = new Map(), minute = 0;
  return {
    async limit({ key }) {
      const now = Math.floor(Date.now() / 60000);
      if (now !== minute) { minute = now; seen = new Map(); }
      seen.set(key, (seen.get(key) || 0) + 1);
      return { success: seen.get(key) <= limit };
    },
  };
}

const mail = SMTP_URL && nodemailer.createTransport(SMTP_URL);
const EMAIL = {
  async send({ to, from, ...rest }) {
    if (!mail || !to) throw Object.assign(new Error(), { code: 'mail is not set up' });
    await mail.sendMail({ ...rest, to, from: MAIL_FROM ? { address: MAIL_FROM, name: from.name } : { address: from.email, name: from.name } });
  },
};
const site = (name, SITE) => {
  const env = { SITE, CONTACT_TO, EMAIL, ASSETS: assets(path.join(import.meta.dirname, 'sites', name, 'public')), PER_PERSON: perMinute(3), OVERALL: perMinute(20) };
  return { fetch: (request) => contact.fetch(request, env) };
};
const org = site('org', 'mnfz.org');
const readerEnv = { READER_ORIGIN, MNFZ_TECH: 'moved', TECH_SITE: site('tech', 'mnfz.tech') };

async function handle(request) {
  const url = new URL(request.url);
  if (url.hostname === 'mnfz.org') return org.fetch(request);
  if (url.hostname === 'www.mnfz.org') return Response.redirect(`https://mnfz.org${url.pathname}${url.search}`, 301);
  // On Modal the app itself refuses these. They would let any visitor fill this server's disk.
  if (request.method !== 'GET' && url.pathname.startsWith('/study-buddy/offline/')) {
    return Response.json({ error: 'Offline downloads are available in the Mnfz Desktop app (Mac & Windows).' }, { status: 400 });
  }
  return reader.fetch(request, readerEnv);
}

const HOP = new Set(['connection', 'keep-alive', 'proxy-connection', 'te', 'trailer', 'transfer-encoding', 'upgrade', 'expect', 'content-length', 'accept-encoding', 'cf-connecting-ip']);
http.createServer({ requestTimeout: 0 }, async (req, res) => {
  try {
    const headers = new Headers();
    for (let i = 0; i < req.rawHeaders.length; i += 2) if (!HOP.has(req.rawHeaders[i].toLowerCase())) headers.append(req.rawHeaders[i], req.rawHeaders[i + 1]);
    headers.set('Accept-Encoding', 'identity'); // Caddy compresses on the way out
    headers.set('CF-Connecting-IP', (req.headers['x-forwarded-for'] || '').split(',').pop().trim() || 'unknown');
    const gone = new AbortController();
    res.on('close', () => gone.abort());
    const hasBody = !['GET', 'HEAD'].includes(req.method);
    const answer = await handle(new Request(new URL(req.url, `https://${req.headers.host}`), {
      method: req.method, headers, signal: gone.signal, redirect: 'manual', ...(hasBody && { body: Readable.toWeb(req), duplex: 'half' }),
    }));
    const out = {};
    for (const [k, v] of answer.headers) if (!['set-cookie', 'connection', 'keep-alive', 'transfer-encoding'].includes(k)) out[k] = v;
    const cookies = answer.headers.getSetCookie();
    if (cookies.length) out['set-cookie'] = cookies;
    res.writeHead(answer.status, out);
    if (answer.body && req.method !== 'HEAD') await pipeline(Readable.fromWeb(answer.body), res);
    else res.end();
  } catch (e) {
    if (res.destroyed) return;
    console.error(req.method, 'failed:', e.cause?.code || e.code || e.name); // no address: it can name a book
    if (!res.headersSent) res.writeHead(502, { 'Content-Type': 'text/plain' });
    res.end('Mnfz is not answering right now. Please try again in a minute.');
  }
}).listen(PORT, () => console.log('ready'));
