// Runs the real Cloudflare Worker source with a stubbed origin (Node strips the types).
import assert from 'node:assert/strict';
import worker from '../worker/modal_proxy.ts';

const calls = [];
globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    return new Response('ok', { status: 302, headers: { location: 'https://al-rayis--mnfz.us-east.modal.run/next' } });
};
const get = (url, init) => worker.fetch(new Request(url, init));

const retired = await get('https://mnfz.tech/mcp/mnfz_pat_secretvalue', { method: 'POST', body: '{}' });
assert.equal(retired.status, 410);
assert.equal(retired.headers.get('cache-control'), 'no-store');
assert.equal(retired.headers.get('referrer-policy'), 'no-referrer');
assert.ok(!(await retired.text()).includes('secretvalue'), 'the secret is never echoed');
assert.equal(calls.length, 0, 'the secret never reaches the origin');

const mcp = await get('https://mnfz.tech/mcp', { method: 'POST', body: '{}' });
assert.equal(calls[0].url, 'https://al-rayis--mnfz.us-east.modal.run/mcp');
assert.equal(calls[0].init.headers.get('x-mnfz-host'), 'mnfz.tech');
assert.equal(calls[0].init.headers.get('x-forwarded-proto'), 'https');
assert.equal(mcp.headers.get('location'), 'https://mnfz.tech/next');

const www = await get('https://www.mnfz.tech/pair?x=1');
assert.equal(www.status, 301);
assert.equal(www.headers.get('location'), 'https://mnfz.tech/pair?x=1');

// The reader's address, and the former one while it still shows the reader.
await get('https://mnfz.app/?doc=a');
assert.equal(calls.at(-1).init.headers.get('x-mnfz-host'), 'mnfz.app');
assert.equal((await get('https://www.mnfz.app/x')).headers.get('location'), 'https://mnfz.app/x');
await worker.fetch(new Request('https://mnfz.tech/'), { MNFZ_TECH: 'reader' });
assert.equal(calls.at(-1).init.headers.get('x-mnfz-host'), 'mnfz.tech');

// After the move: programs are still served there, reader links go on, the rest is the other site.
const site = [];
const moved = { MNFZ_TECH: 'moved', TECH_SITE: { fetch: async (r) => { site.push(new URL(r.url).pathname); return new Response('site'); } } };
const old = (path, init) => worker.fetch(new Request('https://mnfz.tech' + path, init), moved);
for (const path of ['/mcp', '/connect', '/voices', '/synthesize', '/oauth/token', '/oauth/register', '/api/agent/tools/x',
    '/api/whatsapp/webhook',
    '/user/mnjm/entity/1/review', '/user/changes', '/auth/me', '/extract', '/page-image/a/1', '/synthesize/chunks', '/ui/reader.js', '/.well-known/oauth-protected-resource', '/.well-known/oauth-protected-resource/mcp',
    '/.well-known/oauth-authorization-server', '/.well-known/openid-configuration']) {
    const before = calls.length;
    await old(path);
    assert.equal(calls.length, before + 1, path + ' still answers at the former address');
    assert.equal(calls.at(-1).init.headers.get('x-mnfz-host'), 'mnfz.tech');
}
const seen = calls.length;
for (const path of ['/oauth/authorize?client_id=1&state=a%20b', '/pair/ABCD', '/approve?request=x', '/desktop', '/install.sh', '/chrome-extension.zip']) {
    const res = await old(path);
    assert.equal(res.status, 302);
    assert.equal(res.headers.get('location'), 'https://mnfz.app' + path);
}
for (const path of ['/?doc=abc&page=3', '/?note=n1', '/mnjm', '/move']) {
    const html = await (await old(path)).text();
    assert.ok(html.includes(JSON.stringify(path === '/move' ? '/' : path)), path + ' keeps its target');
}
assert.ok(!(await (await old('/?doc=%3C/script%3E</script><b>')).text()).includes('</script><b>'), 'a link cannot inject markup');
assert.equal(await (await old('/')).text(), 'site');
assert.equal(await (await old('/about?utm=1')).text(), 'site');
assert.deepEqual(site, ['/', '/about']);
assert.equal((await old('/mcp/mnfz_pat_x')).status, 410);
assert.equal(calls.length, seen, 'none of these reach the reader');
console.log('worker ok');
