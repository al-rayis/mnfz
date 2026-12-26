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
assert.equal(calls[0].init.headers.get('x-forwarded-host'), 'mnfz.tech');
assert.equal(calls[0].init.headers.get('x-forwarded-proto'), 'https');
assert.equal(mcp.headers.get('location'), 'https://mnfz.tech/next');

const www = await get('https://www.mnfz.tech/pair?x=1');
assert.equal(www.status, 301);
assert.equal(www.headers.get('location'), 'https://mnfz.tech/pair?x=1');
console.log('worker ok');
