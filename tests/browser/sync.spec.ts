import { expect, test, Page, Browser } from '@playwright/test';
import { open, prepare, signIn } from './helpers';

/* One account, one synthetic book, opened in the reader. */
const RUN = Date.now().toString(36);          // a fresh account on every run and repeat
async function reader(page: Page, user: string, doc?: string) {
  await prepare(page);
  await signIn(page, `${user}-${RUN}`);
  if (!doc) {
    const pdf = await (await page.request.get('/samples/en')).body();
    doc = (await (await page.request.post('/extract', { multipart: { file: { name: 'welcome.pdf', mimeType: 'application/pdf', buffer: pdf } } })).json()).doc_id;
  }
  await open(page, `/?doc=${doc}&page=1`);
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 });
  return doc!;
}
const notes = async (page: Page, doc: string) => (await (await page.request.get(`/api/notes?doc_id=${doc}`)).json()).notes;
const addNote = (page: Page, text: string) => page.evaluate((value) => {
  (window as any).eval(`addQuickStickyNote(); stickyNotes[0].text = ${JSON.stringify(value)}; saveStickyNotes();`);
}, text);

test('a note says Saving then Saved, and appears in a second browser for the same account only', async ({ page, browser }, info) => {
  const user = `sync-a-${info.project.name}-${info.repeatEachIndex}`;
  const doc = await reader(page, user);
  await addNote(page, 'written on the laptop');
  await expect(page.locator('#saveState')).toHaveText('Saved to your Mnfz account', { timeout: 10000 });
  const phone = await (await browser.newContext({ viewport: { width: 390, height: 844 }, baseURL: info.project.use.baseURL })).newPage();
  await reader(phone, user, doc);
  await expect.poll(() => phone.evaluate(() => (window as any).eval('stickyNotes.map(n => n.text)'))).toContain('written on the laptop');
  const stranger = await (await browser.newContext({ baseURL: info.project.use.baseURL })).newPage();
  await stranger.request.get(`/__test__/login?user=sync-b-${info.project.name}`);
  expect(await notes(stranger, doc)).toEqual([]);
});

test('offline edits and deletions are kept, then delivered on reconnect', async ({ page, context }, info) => {
  const doc = await reader(page, `sync-off-${info.project.name}-${info.repeatEachIndex}`);
  await addNote(page, 'first');
  await expect(page.locator('#saveState')).toHaveText('Saved to your Mnfz account', { timeout: 10000 });
  await context.route('**/api/**', (r) => r.abort());
  await addNote(page, 'made offline');
  await expect(page.locator('#saveState')).toContainText('Will try your account again', { timeout: 10000 });
  await page.evaluate(() => (window as any).eval("deleteStickyNote(stickyNotes.find(n => n.text === 'first').id)"));
  await context.unroute('**/api/**');
  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await expect.poll(async () => (await notes(page, doc)).map((n: any) => n.text), { timeout: 15000 }).toEqual(['made offline']);
});

test('a drawing follows the account to another browser', async ({ page, browser }, info) => {
  const user = `sync-ink-${info.project.name}-${info.repeatEachIndex}`;
  const doc = await reader(page, user);
  await page.evaluate(() => (window as any).eval("_inkState.strokes.push({id:'ink_test_1',page:1,layerId:'ink',color:'#C62828',width:2,points:[[0.1,0.1],[0.4,0.2]]}); saveDocInkStrokes();"));
  // "Saved" must not appear while the drawing is still waiting to be sent.
  await expect(page.locator('#saveState')).toHaveText('Saving…');
  await expect(page.locator('#saveState')).toHaveText('Saved to your Mnfz account', { timeout: 10000 });
  const other = await (await browser.newContext({ baseURL: info.project.use.baseURL })).newPage();
  await reader(other, user, doc);
  await expect.poll(() => other.evaluate(() => (window as any).eval('_inkState.strokes.map(s => s.id)')), { timeout: 15000 }).toContain('ink_test_1');
});

test('a chapter or rules change made offline is delivered later', async ({ page, context }, info) => {
  const doc = await reader(page, `sync-edit-${info.project.name}-${info.repeatEachIndex}`);
  await context.route('**/api/kg/ontology', (r) => r.abort());
  const status = await page.evaluate(() => fetch('/api/kg/ontology', { method: 'PUT', credentials: 'same-origin',
    headers: (window as any).eval('_workspaceHeaders()'), body: JSON.stringify({ space_id: '', custom_entity_types: ['Field note'], custom_relation_types: [], governance_note: 'kept offline' }) }).then((r) => r.status));
  expect(status).toBe(202);
  await expect(page.locator('#saveState')).toContainText('Will try your account again');
  await context.unroute('**/api/kg/ontology');
  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await expect.poll(async () => JSON.stringify(await (await page.request.get('/api/kg/ontology')).json()), { timeout: 15000 }).toContain('kept offline');
});

test('a voice memo becomes a note on the sentence, and another account never sees it', async ({ page }, info) => {
  const user = `sync-voice-${info.project.name}-${info.repeatEachIndex}`;
  const doc = await reader(page, user);
  // Speech recognition has no headless engine: feed the finished transcript to the same function it calls.
  await page.evaluate(() => (window as any).eval("_finalize('said out loud', 1, '', 4, '')"));
  await expect.poll(async () => (await notes(page, doc)).map((n: any) => [n.text, n.anchor_state, n.startIdx !== null]), { timeout: 10000 })
    .toEqual([['said out loud', 'resolved', true]]);
  await page.evaluate(() => localStorage.setItem('simpletts-notes', JSON.stringify([{ id: 1, text: 'old memo', page: 1, ts: 'x' }])));
  await page.evaluate(() => (window as any).eval('reloadVoiceNotes()'));
  expect(await page.evaluate(() => (window as any).eval('voiceNotes.map(n => n.text)'))).toEqual(['old memo']);
  await signIn(page, user + '-other-' + RUN);
  await page.reload();
  await expect.poll(() => page.evaluate(() => (window as any).eval('voiceNotes.length'))).toBe(0);
});

test('more drawings than fit in one request are all sent', async ({ page }, info) => {
  const doc = await reader(page, `sync-many-${info.project.name}-${info.repeatEachIndex}`);
  await page.evaluate(() => (window as any).eval("_inkState.strokes = Array.from({length: 450}, (_, i) => ({id:'many_'+i,page:1,layerId:'ink',color:'#C62828',width:1,points:[[0.1,0.2],[0.3,0.3]]})); saveDocInkStrokes();"));
  await expect(page.locator('#saveState')).toHaveText('Saved to your Mnfz account', { timeout: 20000 });
  const stored = await (await page.request.post('/api/ink/sync', { data: { doc_id: doc } })).json();
  expect(stored.strokes.length).toBe(450);
});
