import { expect, test, Page, APIRequestContext } from '@playwright/test';
import { randomUUID } from 'crypto';
import { open, prepare, signIn } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';

/* Pair a synthetic assistant and let the reader approve it in the real consent page. */
async function pair(page: Page, request: APIRequestContext, name: string) {
  const started = await request.post('/api/agent/pair/start', { data: { agent_name: name, scopes: ['books:read', 'annotations:suggest'] } });
  if (started.status() === 429) return null;
  const pending = await started.json();
  await page.goto(`/pair/${pending.user_code}`);
  await page.locator('input[name=scope][value="annotations:suggest"]').check();
  await page.locator('button[value=allow]').click();
  const token = (await (await request.post('/api/agent/pair/poll', { data: { device_code: pending.device_code } })).json()).access_token;
  return async (tool: string, args: object) => (await request.post(`/api/agent/tools/${tool}`, { headers: { Authorization: `Bearer ${token}` }, data: args })).json();
}

for (const lang of ['en', 'ar']) {
  test(`assistant marks are attributed, verifiable, copyable and hidden in one tap (${lang})`, async ({ page, request, browserName }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await prepare(page, lang);
    await page.context().addCookies([{ name: 'mnfz_lang', value: lang, url: 'http://127.0.0.1' }]);
    await signIn(page, `suggest-${lang}-${browserName}`);
    const pdf = await (await page.request.get('/samples/en')).body();
    const up = await (await page.request.post('/extract', { multipart: { file: { name: 'welcome.pdf', mimeType: 'application/pdf', buffer: pdf } } })).json();
    const call = await pair(page, request, 'Study helper');
    test.skip(!call, 'pairing rate limit reached in this server run');
    const words = up.pages[0].words;
    const passage = { doc_id: up.doc_id, page: 1, startIdx: 4, endIdx: 7, quote: words.slice(4, 8).map((w: any) => w.text).join(' ') };
    const resolved = await call!('mnfz_resolve_passage', passage);
    const saved = await call!('mnfz_pin_note', { request_id: randomUUID(), purpose: 'question', reason: 'Check the main idea',
      text: 'What changes while you listen?', passage: { ...passage, page_fp: resolved.anchor.page_fp } });
    expect(saved.review).toBe('proposed');

    await open(page, `/?doc=${up.doc_id}&page=1`);
    const card = page.locator('.note-card.assistant'), panel = page.locator('#readingPanel');
    await expect(page.locator('.word-box.hl-assist')).toHaveCount(4, { timeout: 20000 });
    await expect(card).toHaveCount(0);                                        // undecided suggestions wait behind the count
    await page.locator('#suggestChip').click();
    await expect(panel).toContainText('Study helper');
    await expect(panel).toContainText('What changes while you listen?');
    await panel.getByRole('button', { name: lang === 'ar' ? 'احتفاظ' : 'Keep', exact: true }).click();
    await expect(card).toContainText('Study helper');
    await expect(card).toContainText(lang === 'ar' ? 'تحققت منه' : 'Verified by you');
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/1440x900_${lang}_light_assistant_note.png` });

    await card.getByRole('button', { name: lang === 'ar' ? 'تعديل نسخة' : 'Edit a copy' }).click();
    await card.locator('textarea').fill('My own wording');
    await card.getByRole('button', { name: lang === 'ar' ? 'حفظ النسخة' : 'Save copy' }).click();
    await expect(page.locator('.note-card:not(.assistant) textarea')).toHaveValue('My own wording');
    await expect(page.locator('.note-card.assistant')).toHaveCount(0);       // the copy replaces it on screen

    await call!('mnfz_highlight', { request_id: randomUUID(), purpose: 'evidence', reason: 'Another phrase', style: 'marker',
      passage: { doc_id: up.doc_id, page: 1, startIdx: 10, endIdx: 11, quote: words.slice(10, 12).map((w: any) => w.text).join(' ') } });
    await page.evaluate(() => (window as any).MnfzSync.flush());
    await expect(page.locator('#suggestChip')).toBeVisible();
    await expect(page.locator('.word-box.hl-assist')).toHaveCount(2);
    await page.mouse.move(700, 4);
    await page.locator('#readerNavBtn').click();
    await page.getByRole('checkbox', { name: lang === 'ar' ? 'ملاحظات المساعد' : 'Assistant notes' }).uncheck();
    await expect(page.locator('#suggestChip')).toBeHidden();
    await expect(page.locator('.note-card.assistant')).toHaveCount(0);
    await expect(page.locator('.word-box.hl-assist')).toHaveCount(0);
    await expect(page.locator('.note-card:not(.assistant)')).toHaveCount(1);   // personal notes stay
  });
}

test('a drawn area can be marked once by the chosen assistant', async ({ page, request, browserName }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await prepare(page);
  await signIn(page, `area-${browserName}`);
  const pdf = await (await page.request.get('/samples/en')).body();
  const up = await (await page.request.post('/extract', { multipart: { file: { name: 'welcome.pdf', mimeType: 'application/pdf', buffer: pdf } } })).json();
  const call = await pair(page, request, 'Figure helper');
  test.skip(!call, 'pairing rate limit reached in this server run');
  await open(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 20000 });
  await page.keyboard.press('g');
  await page.getByRole('button', { name: 'Mark an area for an assistant' }).click();
  const target = page.locator('.area-catch');
  await expect(target).toBeVisible();
  const box = (await target.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.2, box.y + 200);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.5, box.y + 300);
  await page.mouse.up();
  const field = page.getByRole('textbox', { name: /one-time code/ });
  const region = JSON.parse(await field.inputValue());
  const args = () => ({ request_id: randomUUID(), purpose: 'claim', reason: 'The figure', shape: 'box',
    region: { doc_id: up.doc_id, label: 'Figure one', ...region } });
  const first = await call!('mnfz_draw_callout', args());
  expect(first.ok, JSON.stringify(first)).toBeTruthy();
  await page.evaluate(() => (window as any).MnfzSync.flush());
  const drawn = page.locator('.page-wrap[data-page="1"] .assist-svg rect');
  await expect(drawn).toHaveCount(1, { timeout: 10000 });
  const at = (await drawn.boundingBox())!, sheet = (await page.locator('.page-wrap[data-page="1"]').boundingBox())!;
  expect(Math.abs((at.x - sheet.x) / sheet.width - 0.2)).toBeLessThan(0.02);
  if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/1440x900_en_light_assistant_box.png` });
  const second = await call!('mnfz_draw_callout', args());
  expect(second.error.code).toBe('INVALID_GEOMETRY');
});
