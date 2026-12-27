// The hand-over from mnfz.tech to mnfz.app, with the real Worker answering for both addresses.
import { expect, test, BrowserContext } from '@playwright/test';
import worker from '../../worker/modal_proxy';

const OLD = 'https://mnfz.tech', HOME = 'https://mnfz.app';

async function addresses(context: BrowserContext) {
  await context.route(/^https:\/\/mnfz\.(tech|app)\//, async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === '/blank' || (url.origin === HOME && url.pathname !== '/move'))
      return route.fulfill({ contentType: 'text/html', body: '<title>reader</title>' });
    const res = await worker.fetch(new Request(url), { MNFZ_TECH: 'moved' });
    await route.fulfill({ status: res.status, headers: Object.fromEntries(res.headers), body: await res.text() });
  });
}

const store = (ids: string[], words: string) => `(async () => {
  const db = await new Promise((ok) => { const r = indexedDB.open('simpletts-library-v1', 1);
    r.onupgradeneeded = () => { r.result.createObjectStore('pdfMeta', { keyPath: 'id' }); r.result.createObjectStore('pdfBlob', { keyPath: 'id' }); };
    r.onsuccess = () => ok(r.result); });
  await new Promise((ok, no) => { const tx = db.transaction(['pdfMeta', 'pdfBlob'], 'readwrite');
    for (const id of ${JSON.stringify(ids)}) { tx.objectStore('pdfMeta').put({ id, name: '${words}', owner: 'u1' });
      tx.objectStore('pdfBlob').put({ id, blob: new Blob(['${words}']) }); }
    tx.oncomplete = ok; tx.onabort = () => no(tx.error); }); db.close(); })()`;

test('a browser with nothing saved goes straight to the same book and page', async ({ context, page }) => {
  await addresses(context);
  await page.goto(OLD + '/?doc=abc&page=3', { waitUntil: 'commit' });
  await page.waitForURL(HOME + '/?doc=abc&page=3');
});

test('language and theme alone are not worth a stop', async ({ context, page }) => {
  await addresses(context);
  await page.goto(OLD + '/blank');
  await page.evaluate(() => { localStorage.setItem('mnfz-ui-lang', 'ar'); localStorage.setItem('mnfz-m3-theme', 'dark'); });
  await page.goto(OLD + '/move', { waitUntil: 'commit' });
  await page.waitForURL(HOME + '/');
});

for (const lang of ['en', 'ar']) test(`books, notes and history come along and newer things stay (${lang})`, async ({ playwright, browserName }, info) => {
  // WebKit keeps files in IndexedDB only for a profile on disk, as Safari does outside private browsing.
  const context = await playwright[browserName].launchPersistentContext(info.outputPath('profile'));
  const page = await context.newPage();
  await addresses(context);
  await page.setViewportSize({ width: 320, height: 568 });
  await page.goto(HOME + '/blank');
  await page.evaluate(() => localStorage.setItem('mnfz-reading-stats:u1', 'newer'));
  await page.evaluate(store(['b1'], 'newer'));
  await page.goto(OLD + '/blank');
  await page.evaluate((l) => {
    localStorage.setItem('mnfz-ui-lang', l);
    localStorage.setItem('mnfz-reading-stats:u1', 'older');
    localStorage.setItem('mnfz-sticky-notes:u1:b2', '[{"id":"n1"}]');
    localStorage.setItem('mnfz_user', '{"id":1}');
    localStorage.setItem('unrelated', 'x');
  }, lang);
  await page.evaluate(store(['b1', 'b2'], 'older'));

  await page.goto(OLD + '/?doc=b2&page=2');
  await expect(page.locator('#go')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('lang', lang);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  const [tab] = await Promise.all([context.waitForEvent('page'), page.click('#go')]);
  await tab.waitForURL(HOME + '/?doc=b2&page=2');
  await expect(page.locator('#done')).toBeVisible();

  const got = await tab.evaluate(async () => {
    const db: IDBDatabase = await new Promise((ok) => { const r = indexedDB.open('simpletts-library-v1', 1); r.onsuccess = () => ok(r.result); });
    const all = (s: string) => new Promise<any[]>((ok) => { const q = db.transaction(s).objectStore(s).getAll(); q.onsuccess = () => ok(q.result); });
    const blobs = await all('pdfBlob');
    return { local: { ...localStorage }, meta: (await all('pdfMeta')).map((m) => [m.id, m.name]),
      words: await Promise.all(blobs.map((b) => b.blob.text())) };
  });
  expect(got.local['mnfz-reading-stats:u1']).toBe('newer');
  expect(got.local['mnfz-sticky-notes:u1:b2']).toBe('[{"id":"n1"}]');
  expect(got.local).not.toHaveProperty('mnfz_user');
  expect(got.local).not.toHaveProperty('unrelated');
  expect(got.meta).toEqual([['b1', 'newer'], ['b2', 'older']]);
  expect(got.words).toEqual(['newer', 'older']);

  await page.goto(OLD + '/?doc=b2', { waitUntil: 'commit' });      // offered once
  await page.waitForURL(HOME + '/?doc=b2');
  await context.close();
});

test('another site cannot hand anything over', async ({ context, page }) => {
  await addresses(context);
  await context.route('https://evil.example/', (r) => r.fulfill({ contentType: 'text/html', body: '<button>go</button>' }));
  await page.goto('https://evil.example/');
  await page.evaluate((home) => { document.querySelector('button')!.onclick = () => { (window as any).w = window.open(home + '/move'); }; }, HOME);
  const [tab] = await Promise.all([context.waitForEvent('page'), page.click('button')]);
  await tab.waitForLoadState();
  await page.evaluate((home) => (window as any).w.postMessage({ mnfzMove: 1, to: '/', local: { 'mnfz-x': '1' }, meta: [], blobs: [] }, home), HOME);
  await tab.waitForTimeout(500);
  expect(new URL(tab.url()).pathname).toBe('/move');
  expect(await tab.evaluate(() => localStorage.getItem('mnfz-x'))).toBeNull();
});
