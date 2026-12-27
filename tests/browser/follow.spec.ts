import { expect, test } from '@playwright/test';
import { randomUUID } from 'crypto';
import { open, prepare, signIn } from './helpers';

test('follow is absent by default; when enabled it shows an assistant mark within seconds and then stops', async ({ page, request, browserName }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await prepare(page);
  await signIn(page, `follow-${browserName}`);
  const pdf = await (await page.request.get('/samples/en')).body();
  const up = await (await page.request.post('/extract', { multipart: { file: { name: 'welcome.pdf', mimeType: 'application/pdf', buffer: pdf } } })).json();
  await open(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 20000 });
  await page.keyboard.press('g');
  await expect(page.getByRole('button', { name: /Follow assistant/ })).toHaveCount(0);
  await page.keyboard.press('Escape');

  await page.addInitScript(() => { (window as any).MNFZ_FEATURES = { follow: true }; });
  const pending = await (await request.post('/api/agent/pair/start', { data: { agent_name: 'Live helper', scopes: ['books:read', 'annotations:suggest'] } })).json();
  await page.goto(`/pair/${pending.user_code}`);
  await page.locator('input[name=scope][value="annotations:suggest"]').check();
  await page.locator('button[value=allow]').click();
  const token = (await (await request.post('/api/agent/pair/poll', { data: { device_code: pending.device_code } })).json()).access_token;
  await open(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 20000 });
  await page.keyboard.press('g');
  await page.getByRole('button', { name: /Follow assistant/ }).click();
  await expect.poll(() => page.evaluate(() => (window as any).MnfzSync.following())).toBe(true);
  const words = up.pages[0].words;
  await request.post('/api/agent/tools/mnfz_pin_note', { headers: { Authorization: `Bearer ${token}` }, data: {
    request_id: randomUUID(), purpose: 'question', reason: 'live', text: 'Seen without a refresh?',
    passage: { doc_id: up.doc_id, page: 1, startIdx: 4, endIdx: 7, quote: words.slice(4, 8).map((w: any) => w.text).join(' ') } } });
  await expect(page.locator('#suggestChip')).toBeVisible({ timeout: 8000 });
  await page.locator('#suggestChip').click();
  await expect(page.locator('#readingPanel')).toContainText('Seen without a refresh?');
  await page.evaluate(() => (window as any).MnfzSync.stopFollow());
  expect(await page.evaluate(() => (window as any).MnfzSync.following())).toBe(false);
});
