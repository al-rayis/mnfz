// Runs only for POST /contact/send on mnfz.tech and mnfz.org. Everything else is a static page.
// It checks the form and emails it. Nothing is stored, and no message content is logged.
const HOSTS = ['mnfz.tech', 'www.mnfz.tech', 'mnfz.org', 'www.mnfz.org'];
const MAX = { name: 100, email: 200, message: 5000 };
const FROM = { email: 'contact-form@mnfz.tech', name: 'Mnfz contact form' };

// Invisible control characters could break an email header or hide text.
const clean = (v) => String(v ?? '').replace(/\r\n?/g, '\n').replace(/[\u0000-\u0009\u000b-\u001f\u007f\u200b\u202a-\u202e\u2066-\u2069]/g, ' ').trim();
const line = (v) => clean(v).replace(/\s+/g, ' ');

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== '/contact/send') return env.ASSETS.fetch(request);
    if (request.method !== 'POST') return new Response('Method not allowed', { status: 405, headers: { Allow: 'POST' } });

    let lang = 'en';
    const wantsJson = (request.headers.get('Accept') || '').includes('application/json');
    const reply = (status, result) => wantsJson
      ? Response.json({ result }, { status, headers: { 'Cache-Control': 'no-store' } })
      : new Response(null, { status: 303, headers: { Location: `${lang === 'ar' ? '/ar' : ''}/contact/#${result === 'sent' ? 'sent' : 'problem'}`, 'Cache-Control': 'no-store' } });

    let origin = '';
    try { origin = new URL(request.headers.get('Origin')).host; } catch {}
    if (origin !== url.host && !HOSTS.includes(origin)) return reply(403, 'problem');

    const body = await readSmall(request, 40000);
    if (body === null) return reply(413, 'invalid');
    const form = new URLSearchParams(body);
    if (form.get('lang') === 'ar') lang = 'ar';
    // People never see this field. Anything in it came from a spam bot, which is told all is well.
    if (form.get('website')) return reply(200, 'sent');

    const name = line(form.get('name')), email = line(form.get('email')), message = clean(form.get('message'));
    if (!name || name.length > MAX.name || !message || message.length > MAX.message
      || email.length > MAX.email || !/^[^\s@<>(),;:"\\[\]]+@[^\s@<>(),;:"\\[\]]+\.[^\s@<>(),;:"\\[\]]+$/.test(email)) return reply(400, 'invalid');

    const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
    if (!(await env.PER_PERSON.limit({ key: ip })).success || !(await env.OVERALL.limit({ key: 'all' })).success) return reply(429, 'busy');

    try {
      await env.EMAIL.send({
        to: env.CONTACT_TO, from: FROM, replyTo: email,
        subject: `${env.SITE}: message from ${name}`,
        text: `${message}\n\n----\nName: ${name}\nEmail: ${email}\nSent from the contact form on ${env.SITE} (${lang === 'ar' ? 'Arabic' : 'English'} page).\nReply to this email to answer them.`,
      });
    } catch (e) {
      console.error('contact form could not send', e.code || e.name);
      return reply(502, 'problem');
    }
    return reply(200, 'sent');
  },
};

async function readSmall(request, limit) {
  if (Number(request.headers.get('Content-Length')) > limit) return null;
  if (!request.body) return '';
  const parts = []; let size = 0;
  for await (const chunk of request.body) {
    size += chunk.byteLength;
    if (size > limit) return null;
    parts.push(chunk);
  }
  return new Blob(parts).text();
}
