import { expect, test, Page } from '@playwright/test';
import { execFileSync } from 'child_process';
import { readFileSync } from 'fs';
import { noOverflow, open, prepare, signIn } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';
const PDFS = '.test-pdfs';
test.beforeAll(() => { execFileSync('.venv311/bin/python', ['tests/make_pdfs.py', PDFS]); });

async function book(page: Page, user: string, count: number, lang = 'en') {
  await prepare(page, lang);
  await signIn(page, user);
  const up = await (await page.request.post('/extract', { multipart: { file: { name: 'a.pdf', mimeType: 'application/pdf', buffer: readFileSync(`${PDFS}/annotated-320.pdf`) } }, timeout: 60000 })).json();
  const notes = Array.from({ length: count }, (_, k) => ({ id: `sn_${user}_${k}`, doc_id: up.doc_id, page: 1, startIdx: 6 + k * 5, endIdx: 7 + k * 5,
    quote: up.pages[0].words.slice(6 + k * 5, 8 + k * 5).map((w: any) => w.text).join(' '), text: `Note ${k + 1}`, ts: Date.now() + k }));
  if (count) await page.request.post('/api/notes/sync', { data: { doc_id: up.doc_id, notes } });
  await open(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached({ timeout: 30000 });
  return up;
}

const inside = (page: Page) => page.evaluate(() => {
  const sheet = document.querySelector('.page-wrap[data-page="1"]')!.getBoundingClientRect();
  const items = [...document.querySelectorAll('.note-margin > *')].map((n) => n.getBoundingClientRect());
  return {
    count: items.length,
    overlaps: items.filter((a, i) => items.some((b, j) => j > i && a.top < b.bottom - 1 && a.bottom > b.top + 1)).length,
    outside: items.filter((a) => a.top < sheet.top - 1 || a.bottom > sheet.bottom + 1).length,
    leaders: document.querySelectorAll('.note-leaders line').length,
  };
});

for (const [width, height, lang] of [[1440, 900, 'en'], [1024, 768, 'ar']] as const) {
  test(`25 notes on one page group instead of spilling (${width} ${lang})`, async ({ page, browserName }) => {
    await page.setViewportSize({ width, height });
    await book(page, `dense-${width}-${browserName}`, 25, lang);
    await expect(page.locator('.note-group').first()).toBeVisible();
    const before = await inside(page);
    expect(before).toMatchObject({ overlaps: 0, outside: 0 });
    expect(before.leaders).toBe(before.count);
    await noOverflow(page);
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/${width}x${height}_${lang}_light_dense_notes.png` });
    await page.locator('.note-group').first().click();
    await expect(page.locator('.note-panel .note-card').first()).toBeVisible();
    await page.locator('.note-panel-close').click();
    await expect(page.locator('.note-panel')).toHaveCount(0);
  });
}

test('close tabs share one counted tab on a phone', async ({ page, browserName }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await book(page, `tabs-dense-${browserName}`, 25);
  const tabs = page.locator('.note-tab');
  await expect(tabs.first()).toBeVisible();
  expect(await inside(page)).toMatchObject({ overlaps: 0, outside: 0 });
  await page.locator('.note-tab[data-group]').first().click();
  await expect(page.locator('#noteSheet [role=status]')).toContainText('of 25');
});

test('"+ Note" asks for the words, then saves beside them', async ({ page, browserName }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const up = await book(page, `plus-${browserName}`, 0);
  await page.evaluate(() => (window as any).addQuickStickyNote());
  await expect(page.locator('.reconnect-hint')).toBeVisible();
  const from = (await page.locator('.page-wrap[data-page="1"] .word-box').nth(9).boundingBox())!;
  const to = (await page.locator('.page-wrap[data-page="1"] .word-box').nth(12).boundingBox())!;
  await page.mouse.move(from.x + 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + 2, to.y + to.height / 2);
  await page.mouse.up();
  await expect(page.locator('.reconnect-hint')).toHaveCount(0);
  await expect(page.locator('.note-card textarea')).toBeFocused();
  await page.keyboard.type('tied to words');
  await expect.poll(async () => (await (await page.request.get(`/api/notes?doc_id=${up.doc_id}`)).json()).notes
    .map((n: any) => [n.text, n.startIdx, n.endIdx, n.anchor_state])).toEqual([['tied to words', 9, 12, 'resolved']]);
});

test('return to the audio position after browsing away', async ({ page, browserName }) => {
  test.skip(browserName !== 'chromium', 'headless WebKit has no audio output here');
  test.setTimeout(90000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await book(page, `audio-${browserName}`, 0);
  await page.locator('#playMain').click();
  await expect(page.locator('.word-box.hl-word').first()).toBeAttached({ timeout: 45000 });
  await page.evaluate(() => (window as any).MnfzReader.goPage(200));
  await page.mouse.move(700, 4);
  await page.locator('#readerNavBtn').click();
  await page.getByRole('button', { name: 'Go to audio position' }).click();
  await expect.poll(() => page.locator('#viewer').evaluate((v) => {
    const word = v.querySelector('.word-box.hl-word');
    if (!word) return false;
    const a = word.getBoundingClientRect(), b = v.getBoundingClientRect();
    return a.bottom > b.top && a.top < b.bottom;
  }), { timeout: 15000 }).toBe(true);
});
