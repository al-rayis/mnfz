import { expect, test, devices, Page, APIRequestContext } from '@playwright/test';
import { randomUUID } from 'crypto';
import { execFileSync } from 'child_process';
import { readFileSync } from 'fs';
import { fullyVisible, noOverflow, open, prepare, signIn } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';
test.beforeAll(() => { execFileSync('.venv311/bin/python', ['tests/make_pdfs.py', '.test-pdfs']); });
const run = (page: Page, code: string) => page.evaluate((c) => (window as any).eval(c), code);
const upload = async (page: Page, buffer: Buffer) => (await page.request.post('/extract', { multipart: { file: { name: 'Welcome book.pdf', mimeType: 'application/pdf', buffer } }, timeout: 60000 })).json();
const sample = async (page: Page, lang = 'en') => upload(page, await (await page.request.get(`/samples/${lang}`)).body());
const ready = async (page: Page, path: string) => { await open(page, path); await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 }); };
const act = (page: Page, name: string) => page.locator('#readingPanel').getByRole('button', { name, exact: true });

async function pair(page: Page, request: APIRequestContext, name: string, scopes = ['annotations:suggest']) {
  const pending = await (await request.post('/api/agent/pair/start', { data: { agent_name: name, scopes: ['books:read', ...scopes] } })).json();
  await page.goto(`/pair/${pending.user_code}`);
  for (const scope of scopes) await page.locator(`input[name=scope][value="${scope}"]`).check();
  await page.locator('button[value=allow]').click();
  const token = (await (await request.post('/api/agent/pair/poll', { data: { device_code: pending.device_code } })).json()).access_token;
  return (tool: string, args: object) => request.post(`/api/agent/tools/${tool}`, { headers: { Authorization: `Bearer ${token}` }, data: args });
}
const pin = (up: any, a: number, b: number, text: string) => ({ request_id: randomUUID(), purpose: 'question', reason: 'Main idea', text,
  passage: { doc_id: up.doc_id, page: 1, startIdx: a, endIdx: b, quote: up.pages[0].words.slice(a, b + 1).map((w: any) => w.text).join(' ') } });

test('tap a sentence: highlight, undo, note, reopen; the saved range is the sentence', async ({ page, browserName }, info) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await prepare(page);
  await signIn(page, `tap-${browserName}-${info.repeatEachIndex}`);
  const up = await sample(page);
  await ready(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('#radialToolDial')).toBeHidden();
  const words = up.pages[0].words.map((w: any) => w.text);
  const lo = words.indexOf('Try'), hi = words.findIndex((w: string, i: number) => i > lo && w.endsWith('.'));
  await page.locator(`.word-box[data-widx="${lo + 3}"]`).click();
  await expect(page.locator('#readingPanel .rd-quote')).toHaveText(words.slice(lo, hi + 1).join(' '));
  await expect(page.locator('.word-box.sent-on')).toHaveCount(hi - lo + 1);
  expect(await run(page, 'isPlaying')).toBe(false);                               // a tap no longer starts the voice by surprise
  await act(page, 'Highlight').click();
  const range = () => run(page, 'stickyNotes.map((n) => [n.page, n.startIdx, n.endIdx, n.text])');
  expect(await range()).toEqual([[1, lo, hi, '']]);
  await page.locator('#readingToast').getByRole('button', { name: 'Undo' }).click();
  expect(await range()).toEqual([]);
  await page.locator(`.word-box[data-widx="${lo}"]`).click();
  await act(page, 'Note').click();
  await page.locator('#readingPanel textarea').fill('Half a thou');
  await page.keyboard.press('Escape');                                            // closing by accident keeps the draft
  await page.waitForTimeout(700);                                                 // not a double click
  await page.locator(`.word-box[data-widx="${lo}"]`).click();
  await act(page, 'Note').click();
  await expect(page.locator('#readingPanel textarea')).toHaveValue('Half a thou');
  await page.locator('#readingPanel textarea').fill('Half a thought');
  await act(page, 'Save note').click();
  await expect(page.locator('#saveState')).toHaveText('Saved to your Mnfz account', { timeout: 15000 });
  const saved = await (await page.request.get(`/api/notes?doc_id=${up.doc_id}`)).json();
  expect(saved.notes.map((n: any) => [n.startIdx, n.endIdx, n.text])).toEqual([[lo, hi, 'Half a thought']]);
  await page.locator(`.word-box[data-widx="${lo}"]`).click();
  await expect(act(page, 'Open note')).toBeVisible();
});

test('Ask sends the sentence, and Listen starts at the sentence', async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 768 });
  await prepare(page);
  const chat: any[] = [];
  await page.route('**/study-buddy/chat', async (r) => { chat.push(r.request().postDataJSON()); await r.fulfill({ json: { reply: 'Look at the verb first.' } }); });
  await open(page);
  await page.evaluate(() => (window as any).loadSamplePdf('en'));
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 });
  await run(page, 'window.__asked = []; window.generateAndPlay = (p, i) => window.__asked.push([p, i, speakable.length > 0])');
  const lo = await run(page, "pdfPages[0].words.findIndex((w) => w.text === 'Try')");
  await page.locator(`.word-box[data-widx="${lo + 2}"]`).click();
  await act(page, 'Listen').click();
  await expect.poll(() => run(page, '__asked')).toEqual([[1, lo, true]]);
  await page.locator(`.word-box[data-widx="${lo + 5}"]`).dblclick();
  await expect.poll(() => run(page, '__asked')).toEqual([[1, lo, true], [1, lo + 5, true]]);       // a double click starts at the word itself
  await expect(page.locator('#readingPanel')).toBeHidden();
  await run(page, 'isPlaying = false');
  await page.waitForTimeout(700);
  await page.locator(`.word-box[data-widx="${lo + 2}"]`).click();
  await act(page, 'Ask').click();
  await expect(page.locator('#studyBuddyPane')).toContainText('Look at the verb first.');
  expect(chat[0].history.at(-1).content).toContain('Try the Red Pen tool');
});

const VIEWS: [string, any, string][] = [['phone', devices['iPhone 13'], 'en'], ['small phone', { viewport: { width: 320, height: 568 }, hasTouch: true }, 'ar'], ['desktop', { viewport: { width: 1440, height: 900 } }, 'ar']];
for (const [name, device, lang] of VIEWS) {
  const { defaultBrowserType, ...options } = device;
  test.describe(`text view on ${name}`, () => {
    test.use(options);
    test(`same words, same place, both ways (${lang})`, async ({ page, browserName }) => {
      const errors = await prepare(page, lang);
      await signIn(page, `text-${name.replace(' ', '')}-${browserName}`);
      const up = await sample(page, lang);
      await ready(page, `/?doc=${up.doc_id}&page=1`);
      if (name === 'desktop') { await page.mouse.move(700, 4); await page.waitForTimeout(500); }       // the header slides in
      const view = (v: string) => page.locator(`#viewSwitch [data-view="${v}"]`);
      for (const sel of name === 'small phone' ? ['#viewSwitch', '#readerNavBtn'] : ['#viewSwitch', '#comfortBtn', '#readerNavBtn']) await fullyVisible(page, sel);
      await view('text').click();
      await expect(page.locator('#textView')).toBeVisible();
      const shown = await page.locator('.tv-col .w').evaluateAll((all) => all.map((w) => Number((w as HTMLElement).dataset.w)).sort((a, b) => a - b));
      expect(shown).toEqual(up.pages[0].words.map((w: any, i: number) => (w.skip ? -1 : i)).filter((i: number) => i >= 0));      // nothing lost, nothing twice
      expect(await page.locator('.tv-col p').first().evaluate((p) => parseFloat(getComputedStyle(p).fontSize))).toBeGreaterThanOrEqual(18);
      await noOverflow(page);
      await page.locator('.tv-col .s').nth(1).locator('.w').first().click();
      await expect(page.locator('#readingPanel')).toBeVisible();
      await page.locator('#readingPanel .rd-acts button').nth(1).click();
      expect(await page.locator('.tv-col .mark').count()).toBeGreaterThan(0);
      if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/${name.replace(' ', '_')}_${lang}_text_view.png` });
      if (name === 'desktop') { await page.mouse.move(700, 400); await page.mouse.move(700, 4); await page.waitForTimeout(500); }
      await view('page').click();
      await expect(page.locator('#textView')).toBeHidden();
      await expect(page.locator('.word-box.hl-red-note').first()).toBeAttached({ timeout: 15000 });
      expect(errors).toEqual([]);
    });
  });
}

test('Arabic text: a full stop stored first is read last, and lines join into paragraphs', async ({ page }) => {
  await prepare(page, 'ar');
  await open(page);
  await page.evaluate(() => (window as any).loadSamplePdf('ar'));
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 });
  await run(page, "MnfzReading.setView('text')");
  const paragraphs = await page.locator('.tv-col p').allInnerTexts();
  expect(paragraphs[0].trim()).toMatch(/متزامن\s?\.$/);
  expect(paragraphs[0]).toContain('مع تظليل متزامن');
  for (const p of paragraphs) expect(p.trim()).not.toMatch(/^\./);
  await page.locator('.tv-col p').last().locator('.w').first().click();
  await expect(page.locator('#readingPanel .rd-quote')).toHaveText(paragraphs.at(-1)!.trim());      // the panel shows it in reading order too
});

test('a 320-page book in Text view: bounded, no page pictures, jumps and progress agree', async ({ page, browserName }) => {
  test.setTimeout(120000);
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  await signIn(page, `text320-${browserName}`);
  const up = await upload(page, readFileSync('.test-pdfs/annotated-320.pdf'));
  await ready(page, `/?doc=${up.doc_id}&page=1`);
  await run(page, "MnfzReading.setView('text')");
  await page.waitForTimeout(1500);
  let pictures = 0;
  page.on('request', (r) => { if (r.url().includes('/page-image/')) pictures++; });
  const stats = () => page.evaluate(() => (window as any).MnfzText.stats());
  const scroll = (by: number) => page.locator('#textView').evaluate((v, n) => { v.scrollTop += n; }, by);
  for (let i = 0; i < 40; i++) { await scroll(600); await page.waitForTimeout(40); expect((await stats()).full).toBeLessThanOrEqual(12); }
  expect(await run(page, 'visiblePage')).toBeGreaterThan(3);
  await page.evaluate(() => (window as any).MnfzReader.goPage(250));
  await expect.poll(() => run(page, 'visiblePage')).toBe(250);
  const onScreen = () => page.locator('#textView').evaluate((v) => {
    const top = v.getBoundingClientRect().top + 90;
    return Number([...v.querySelectorAll<HTMLElement>('section')].filter((s) => s.getBoundingClientRect().top <= top).pop()!.dataset.page);
  });
  expect(await onScreen()).toBe(250);
  // Scrolling up into pages that were never drawn must not throw the reader somewhere else.
  for (let i = 0; i < 12; i++) { await scroll(-300); await page.waitForTimeout(40); }
  const at = await onScreen();
  expect(at).toBeLessThanOrEqual(250);
  expect(at).toBeGreaterThan(238);
  expect(pictures).toBe(0);
  expect((await stats()).full).toBeLessThanOrEqual(12);
  await run(page, "MnfzReading.setView('page')");
  await expect.poll(() => run(page, `pageDOM[${at}].rendered || pageDOM[${at + 1}].rendered`), { timeout: 15000 }).toBe(true);
  expect(Math.abs((await run(page, 'MnfzReader.position().page')) - at)).toBeLessThanOrEqual(1);
});

for (const view of ['page', 'text']) {
  test(`listening keeps one sentence clear in ${view} view, and lets go on pause`, async ({ page, browserName }) => {
    test.skip(browserName !== 'chromium', 'headless WebKit has no audio output here');
    test.setTimeout(90000);
    await page.setViewportSize({ width: 390, height: 844 });
    await prepare(page);
    await open(page);
    await page.evaluate(() => (window as any).loadSamplePdf('en'));
    await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 });
    if (view === 'text') await run(page, "MnfzReading.setView('text')");
    await page.locator('#playMain').click();
    const focus = page.locator(view === 'text' ? '#textView.listening .s.now' : '.page-wrap.speaking > .rd-veil');
    await expect(focus).toBeAttached({ timeout: 45000 });
    if (view === 'page') {
      const clear = await run(page, `(() => { const holes = [...document.querySelectorAll('#rdVeil rect')].slice(1).map((r) => ['x','y','width','height'].map((a) => Number(r.getAttribute(a))));
        const w = pdfPages[currentPage - 1].words[speakMap[currentHLIdx]]; return holes.some(([x, y, a, b]) => w.x0 >= x && w.x1 <= x + a && w.y0 >= y && w.y1 <= y + b); })()`);
      expect(clear).toBe(true);
    } else {
      const spoken = page.locator('.tv-col .w.on');
      const before = await spoken.getAttribute('data-w');
      await expect.poll(() => spoken.getAttribute('data-w'), { timeout: 20000 }).not.toBe(before);
      await expect.poll(() => page.locator('.tv-col .s:not(.now)').first().evaluate((s) => Number(getComputedStyle(s).opacity))).toBeLessThan(1);
    }
    await page.locator('#playMain').click();
    await expect(page.locator(view === 'text' ? '#textView.listening' : '.rd-veil')).toHaveCount(0, { timeout: 5000 });
  });
}

test('suggestions: a count, one at a time, keep, edit, dismiss, each with undo', async ({ page, request, browserName }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  await signIn(page, `review-${browserName}`);
  const up = await sample(page);
  const call = await pair(page, request, 'Study helper');
  const first = await (await call('mnfz_pin_note', pin(up, 4, 6, 'First question?'))).json();
  const second = await (await call('mnfz_pin_note', pin(up, 22, 24, 'Second question?'))).json();
  expect([first.ok, second.ok]).toEqual([true, true]);
  await ready(page, `/?doc=${up.doc_id}&page=1`);
  const chip = page.locator('#suggestChip'), panel = page.locator('#readingPanel');
  await expect(chip).toHaveAttribute('aria-label', '2 suggestions', { timeout: 15000 });
  await expect(page.locator('.note-card.assistant, .note-tab.assistant')).toHaveCount(0);         // nothing beside the text until asked
  await expect(page.locator('.word-box.hl-assist')).toHaveCount(6);
  await fullyVisible(page, '#suggestChip');
  await chip.click();
  await expect(panel).toContainText('Suggestion 1 of 2');
  await expect(panel).toContainText('From Study helper');
  for (const width of [320, 390]) {                                                                // the heading stays on one line
    await page.setViewportSize({ width, height: 844 });
    expect((await panel.locator('.rd-head strong').boundingBox())!.height).toBeLessThan(30);
    await noOverflow(page);
  }
  await expect(panel).toContainText('First question?');
  await page.waitForTimeout(700);
  const word = (await page.locator('.word-box[data-widx="6"]').boundingBox())!, sheet = (await panel.boundingBox())!;
  expect(word.y + word.height).toBeLessThanOrEqual(sheet.y);                                      // the passage stays uncovered
  if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/390x844_en_light_one_suggestion.png` });
  const reviews = async () => (await (await page.request.get(`/api/notes?doc_id=${up.doc_id}`)).json()).notes
    .map((n: any) => `${n.origin === 'assistant' ? n.review : 'mine'}:${n.text}`).sort();
  await act(page, 'Dismiss').click();
  await expect(panel).toContainText('Second question?');
  await page.locator('#readingToast').getByRole('button', { name: 'Undo' }).click();
  await expect(panel).toContainText('Suggestion 1 of 2');
  await expect(panel).toContainText('First question?');
  await act(page, 'Keep').click();
  await expect(panel).toContainText('Second question?');
  await act(page, 'Edit').click();
  await panel.locator('textarea').fill('My own words');
  await act(page, 'Save as my note').click();
  await expect(panel).toBeHidden();
  await expect(chip).toBeHidden();
  await expect.poll(reviews).toEqual(['hidden:Second question?', 'mine:My own words', 'verified:First question?']);
  await page.locator('#readingToast').getByRole('button', { name: 'Undo' }).click();
  await expect(panel).toContainText('Second question?');
  await expect.poll(reviews).toEqual(['proposed:Second question?', 'verified:First question?']);
});

for (const lang of ['en', 'ar']) {
  test(`one assistant: permissions, activity, pause and view (${lang})`, async ({ page, request, browserName }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await prepare(page, lang);
    await signIn(page, `manage-${lang}-${browserName}`);
    const up = await sample(page);
    const call = await pair(page, request, 'Study helper');
    expect((await (await call('mnfz_pin_note', pin(up, 4, 6, 'First question?'))).json()).ok).toBe(true);
    await open(page);
    await page.evaluate(() => (window as any).openAgentGatewayModal());
    const sheet = page.locator('#agentGatewayModalOverlay'), say = (en: string, ar: string) => (lang === 'ar' ? ar : en);
    await sheet.getByRole('button', { name: say('Details', 'التفاصيل') }).click();
    await expect(sheet).toContainText('Welcome book');
    await expect(sheet).toContainText(say('Read your notes', 'قراءة ملاحظاتك'));                   // not granted, so listed under "It cannot"
    await expect(sheet).toContainText(say('Waiting for you', 'بانتظارك'));
    await noOverflow(page);
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/375x812_${lang}_light_one_assistant.png` });
    await sheet.getByRole('button', { name: say('Pause', 'إيقاف مؤقت'), exact: true }).click();
    await expect(sheet.locator('.cn-status')).toContainText(say('Paused', 'توقف'));
    expect((await call('mnfz_list_workspaces', {})).status()).toBe(503);
    await sheet.getByRole('button', { name: say('Resume', 'استئناف'), exact: true }).click();
    await expect.poll(async () => (await call('mnfz_list_workspaces', {})).status()).toBe(200);
    await sheet.getByRole('button', { name: say('View', 'عرض'), exact: true }).click();
    await expect(page.locator('#readingPanel')).toContainText('First question?', { timeout: 20000 });
  });
}

test('Continue on Home: hidden for new readers, then the last sentence, and never for another account', async ({ page, browserName }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  await signIn(page, `resume-${browserName}`);
  await open(page);
  await expect(page.locator('#homeResume')).toBeHidden();
  await page.locator('input[type=file][accept*=pdf]').first().setInputFiles('.test-pdfs/annotated-320.pdf');
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 60000 });
  await page.waitForTimeout(1200);
  await page.keyboard.press('Shift');
  await page.evaluate(() => (window as any).MnfzReader.goPage(12));
  await page.waitForTimeout(2200);
  await page.goto('/');
  await expect(page.locator('#homeResume')).toBeVisible({ timeout: 15000 });
  await expect(page.locator('#homeResume')).toContainText('Page 12 of 320');
  await expect(page.locator('#homeResume .rd-last p')).not.toBeEmpty();
  for (const sel of ['#agentStandaloneInput', '#agentUploadPdfBtn', '#agentStandaloneSendBtn']) await fullyVisible(page, sel);
  await noOverflow(page);
  if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/390x844_en_light_home_continue.png` });
  await page.locator('#homeResume').getByRole('button', { name: 'Continue' }).click();
  await expect.poll(() => run(page, 'document.body.classList.contains("reader-active") && visiblePage'), { timeout: 30000 }).toBe(12);
  await page.goto('/');
  await expect(page.locator('#homeResume')).toBeVisible({ timeout: 15000 });
  // Closing the tab straight after moving keeps the new place too.
  await page.locator('#homeResume').getByRole('button', { name: 'Continue' }).click();
  await expect.poll(() => run(page, 'document.body.classList.contains("reader-active") && visiblePage'), { timeout: 30000 }).toBe(12);
  await page.waitForTimeout(1500);
  await page.keyboard.press('Shift');
  await page.evaluate(() => (window as any).MnfzReader.goPage(31));
  await page.waitForTimeout(150);
  await page.goto('/');
  await expect(page.locator('#homeResume')).toContainText('Page 31 of 320', { timeout: 15000 });
  await run(page, "adoptSession({ id: 999999, name: 'Other', email: 'o@example.test' })");
  await expect(page.locator('#homeResume .rd-last')).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem('mnfz-last-line'))).toBeNull();
});

test('drawing and word highlighting start from Go to, say they are on, and end with Done', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  await open(page);
  await page.evaluate(() => (window as any).loadSamplePdf('en'));
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 });
  await run(page, "MnfzReading.setView('text')");
  for (const [name, on] of [['Draw', '_inkState.active'], ['Highlight words', 'penModeActive']]) {
    await page.locator('#readerNavBtn').click();
    await page.locator('#gotoTools').getByRole('button', { name }).click();
    await expect(page.locator('#toolDone')).toBeVisible();
    expect(await run(page, on)).toBe(true);
    await expect(page.locator('#textView')).toBeHidden();                       // these need the page itself
    await page.locator('#toolDone').getByRole('button', { name: 'Done' }).click();
    await expect(page.locator('#toolDone')).toBeHidden();
    expect(await run(page, on)).toBe(false);
  }
});

test('an answer to a note stays out of the suggestion queue, opens from Text view, and View on the assistant page finds it', async ({ page, request, browserName }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  const user = `answered-${browserName}`;
  await signIn(page, user);
  const up = await sample(page), words = up.pages[0].words.map((w: any) => w.text);
  const lo = words.indexOf('Try'), hi = words.findIndex((w: string, i: number) => i > lo && w.endsWith('.'));
  await page.request.post('/api/notes/sync', { data: { doc_id: up.doc_id, notes: [{ id: `sn_${user}`, doc_id: up.doc_id, page: 1, startIdx: lo, endIdx: hi, quote: words.slice(lo, hi + 1).join(' '), text: 'Videos for this', ts: Date.now() }] } });
  const call = await pair(page, request, 'Study helper', ['notes:read', 'annotations:suggest']);
  const saved = await (await call('mnfz_answer_note', { request_id: randomUUID(), doc_id: up.doc_id, note_id: `sn_${user}`, text: 'Start with this one.', resources: [{ title: 'Pens', url: 'https://example.org/pens', kind: 'video' }] })).json();
  expect(saved.ok, JSON.stringify(saved)).toBeTruthy();
  await ready(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('.note-tab.answered')).toHaveCount(1, { timeout: 15000 });
  await expect(page.locator('#suggestChip')).toBeHidden();
  await run(page, "MnfzReading.setView('text')");
  await page.locator('.tv-note').click();
  const panel = page.locator('#readingPanel');
  await expect(panel.locator('textarea')).toHaveValue('Videos for this');
  await expect(panel.locator('.an-short')).toHaveText('Start with this one.');
  await noOverflow(page);
  await panel.getByRole('button', { name: /Read answer/ }).click();
  await expect(page.locator('#answersSheet').getByRole('link', { name: 'Pens' })).toBeVisible();
  await expect(panel).toBeHidden();
  await open(page);
  await page.evaluate(() => (window as any).openAgentGatewayModal());
  const sheet = page.locator('#agentGatewayModalOverlay');
  await sheet.getByRole('button', { name: 'Details' }).click();
  await expect(sheet).toContainText('Answer your notes');
  await expect(sheet).toContainText('Answered your note on page 1');
  await sheet.getByRole('button', { name: 'View', exact: true }).click();
  await expect(page.locator(`.note-card[data-note="sn_${user}"] .an-short`)).toHaveText('Start with this one.', { timeout: 20000 });
});
