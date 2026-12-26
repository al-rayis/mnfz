import { expect, test, Page } from '@playwright/test';
import { execFileSync } from 'child_process';
import { mkdirSync, readFileSync, writeFileSync, appendFileSync } from 'fs';
import { noOverflow, open, prepare, signIn } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';
const PDFS = '.test-pdfs';
const BENCH = 'reviews/MNFZ_REDESIGN_REVIEW/evidence/benchmarks.jsonl';

test.beforeAll(() => {
  mkdirSync('reviews/MNFZ_REDESIGN_REVIEW/evidence', { recursive: true });
  execFileSync('.venv311/bin/python', ['tests/make_pdfs.py', PDFS]);
});

/* Upload a synthetic book, attach notes to exact words through the API, then open it. */
async function book(page: Page, name: string, user: string, perPage: (n: number) => number[], lang = 'en', theme = 'light') {
  const errors = await prepare(page, lang, theme);
  await signIn(page, user);
  const buffer = readFileSync(`${PDFS}/${name}`);
  const up = await (await page.request.post('/extract', { multipart: { file: { name, mimeType: 'application/pdf', buffer } }, timeout: 60000 })).json();
  const notes: any[] = [];
  up.pages.forEach((p: any, i: number) => perPage(i + 1).forEach((start, k) => notes.push({
    id: `sn_${user}_${i + 1}_${k}`, doc_id: up.doc_id, page: i + 1, startIdx: start, endIdx: start + 2,
    quote: p.words.slice(start, start + 3).map((w: any) => w.text).join(' '), text: `Note ${k + 1} on page ${i + 1}`, ts: Date.now(),
  })));
  for (let at = 0; at < notes.length; at += 300) {
    expect((await page.request.post('/api/notes/sync', { data: { doc_id: up.doc_id, notes: notes.slice(at, at + 300) }, timeout: 60000 })).ok()).toBeTruthy();
  }
  await open(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached({ timeout: 30000 });
  return { errors, doc: up.doc_id as string, pages: up.pages, total: notes.length };
}

/* Largest difference, in CSS pixels, between the drawn word boxes and the server's stored rectangles. */
/* A mouse user reveals the calm header by moving to the top edge; on touch it is always there. */
async function goTo(page: Page) {
  await page.mouse.move(page.viewportSize()!.width / 2, 300);
  await page.mouse.move(page.viewportSize()!.width / 2, 4);
  await page.locator('#readerNavBtn').click();
}

async function anchorError(page: Page, doc: string, pageNo: number) {
  const { notes } = await (await page.request.get(`/api/notes?doc_id=${doc}`)).json();
  const mine = notes.filter((n: any) => n.page === pageNo && n.anchor_state === 'resolved');
  expect(mine.length).toBeGreaterThan(0);
  return page.evaluate((list) => {
    let worst = 0;
    for (const note of list) {
      const wrap = document.querySelector(`.page-wrap[data-page="${note.page}"]`) as HTMLElement;
      const layer = wrap.querySelector('.word-layer')!.getBoundingClientRect();
      const boxes = [...wrap.querySelectorAll('.word-box')].slice(note.startIdx, note.endIdx + 1).map((b) => b.getBoundingClientRect());
      const got = [Math.min(...boxes.map((b) => b.left)) - layer.left, Math.min(...boxes.map((b) => b.top)) - layer.top,
        Math.max(...boxes.map((b) => b.right)) - layer.left, Math.max(...boxes.map((b) => b.bottom)) - layer.top];
      const [x, y, w, h] = note.bbox;
      const want = [x * layer.width, y * layer.height, (x + w) * layer.width, (y + h) * layer.height];
      got.forEach((v, i) => { worst = Math.max(worst, Math.abs(v - want[i])); });
    }
    return worst;
  }, mine);
}

const overlaps = (page: Page, selector: string) => page.evaluate((sel) => {
  const boxes = [...document.querySelectorAll(sel)].map((n) => n.getBoundingClientRect());
  const pages = [...document.querySelectorAll('.page-wrap')].map((n) => n.getBoundingClientRect());
  const hit = (a: DOMRect, b: DOMRect) => a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1;
  return {
    count: boxes.length,
    eachOther: boxes.filter((a, i) => boxes.some((b, j) => j > i && hit(a, b))).length,
    onPages: boxes.filter((a) => pages.some((p) => hit(a, p))).length,
  };
}, selector);

for (const [width, height, lang] of [[1440, 900, 'en'], [1024, 768, 'ar']] as const) {
  test(`margin notes ${width}x${height} ${lang}: beside the page, never on the text, anchored within 1px`, async ({ page, browserName }) => {
    await page.setViewportSize({ width, height });
    const { errors, doc } = await book(page, 'bilingual-220.pdf', `margin-${width}-${browserName}`, (n) => (n < 4 ? [3, 5, 9] : []), lang);
    await expect(page.locator('.note-card').first()).toBeVisible();
    expect(await overlaps(page, '.note-card')).toMatchObject({ eachOther: 0, onPages: 0 });
    await noOverflow(page);
    expect(await anchorError(page, doc, 1)).toBeLessThanOrEqual(1);
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/${width}x${height}_${lang}_light_reader_notes.png` });
    await page.evaluate(() => (window as any).MnfzReader.setZoom(1.4));
    await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached();
    expect(await anchorError(page, doc, 1)).toBeLessThanOrEqual(1);
    await page.setViewportSize({ width: height, height: width });
    await page.waitForTimeout(700);
    await page.evaluate(() => (window as any).MnfzReader.setZoom(1));
    await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached();
    expect(await anchorError(page, doc, 1)).toBeLessThanOrEqual(1);
    expect(errors).toEqual([]);
  });
}

for (const [width, height, lang, theme] of [[320, 568, 'en', 'light'], [390, 844, 'ar', 'dark'], [768, 1024, 'en', 'light']] as const) {
  test(`note tabs and sheet ${width}x${height} ${lang} ${theme}: the passage stays uncovered`, async ({ page, browserName }) => {
    await page.setViewportSize({ width, height });
    const { errors, doc } = await book(page, 'bilingual-220.pdf', `tabs-${width}-${browserName}`, (n) => (n < 3 ? [3, 5] : []), lang, theme);
    await expect(page.locator('.note-tab').first()).toBeVisible();
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
    expect(await overlaps(page, '.note-tab')).toMatchObject({ eachOther: 0, onPages: 0 });
    await noOverflow(page);
    await page.locator('.note-tab').first().click();
    await expect(page.locator('#noteSheet')).toBeVisible();
    await page.waitForTimeout(400);
    const sheetTop = (await page.locator('#noteSheet').boundingBox())!.y;
    const viewer = (await page.locator('#viewer').boundingBox())!;
    expect(viewer.y + viewer.height).toBeLessThanOrEqual(sheetTop + 1);
    const word = (await page.locator('.page-wrap[data-page="1"] .word-box').nth(3).boundingBox())!;
    expect(word.y).toBeGreaterThanOrEqual(viewer.y);
    expect(word.y + word.height).toBeLessThanOrEqual(sheetTop);
    await page.getByRole('button', { name: lang === 'ar' ? 'التالية' : 'Next', exact: true }).click();
    await expect(page.locator('#noteSheet [role=status]')).toContainText('2');
    const before = (await page.locator('#noteSheet').boundingBox())!.height;
    await page.locator('.note-grip').press('ArrowUp');
    expect((await page.locator('#noteSheet').boundingBox())!.height).toBeGreaterThan(before);
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/${width}x${height}_${lang}_${theme}_note_sheet.png` });
    expect(await anchorError(page, doc, 1)).toBeLessThanOrEqual(1);
    expect(errors).toEqual([]);
  });
}

test('320 pages with 400 notes: bounded rendering and every navigation control', async ({ page, browserName }) => {
  test.setTimeout(180000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const started = Date.now();
  const { errors, total } = await book(page, 'annotated-320.pdf', `long-${browserName}`, (n) => (n <= 80 ? [2, 20] : [2]));
  expect(total).toBe(400);
  const openMs = Date.now() - started;
  const stats = () => page.evaluate(() => (window as any).MnfzReader.stats());
  const jumps: number[] = [];
  for (const target of [300, 40, 160, 319, 1, 250]) {
    await goTo(page);
    const field = page.locator('#gotoSheet input[type=number]');
    await field.fill(String(target));
    const at = Date.now();
    await field.press('Enter');
    await expect(page.locator(`.page-wrap[data-page="${target}"] .word-box`).first()).toBeAttached({ timeout: 20000 });
    jumps.push(Date.now() - at);
    await page.waitForTimeout(250);
    const now = await stats();
    expect(now.rendered).toBeLessThanOrEqual(12);
    expect(now.cards).toBeLessThanOrEqual(16);
  }
  await goTo(page);
  await page.locator('#gotoBack').click();
  await expect.poll(() => page.locator('#pageInput').inputValue()).toBe('1');
  await goTo(page);
  await page.getByRole('combobox', { name: 'Chapters' }).selectOption('201');
  await expect(page.locator('.page-wrap[data-page="201"] .word-box').first()).toBeAttached();
  await goTo(page);
  await page.getByRole('button', { name: 'Next note' }).click();
  await expect(page.locator('.note-card.focused')).toBeVisible();
  await goTo(page);
  await page.getByRole('combobox', { name: 'Show notes' }).selectOption('assistant');
  await page.keyboard.press('Escape');
  await expect(page.locator('.note-card')).toHaveCount(0);
  const end = await stats();
  const heap = browserName === 'chromium' ? await page.evaluate(() => (performance as any).memory?.usedJSHeapSize || 0) : 0;
  appendFileSync(BENCH, JSON.stringify({ browser: browserName, pages: 320, notes: 400, open_ms: openMs, jump_ms: jumps, ...end, js_heap_bytes: heap }) + '\n');
  expect(Math.max(...jumps)).toBeLessThan(5000);
  expect(errors).toEqual([]);
});

test('warm paper keeps the PDF pixels and can be chosen from Go to', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await book(page, 'annotated-320.pdf', 'warm', () => []);
  await goTo(page);
  await page.getByRole('button', { name: 'Warm paper' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-paper', 'warm');
  await expect(page.locator('.page-wrap[data-page="1"] .word-layer')).toHaveCSS('mix-blend-mode', 'multiply');
});

test('keyboard: G opens Go to, and focusing the header reveals it', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await book(page, 'annotated-320.pdf', 'keys', () => []);
  await page.keyboard.press('g');
  await expect(page.locator('#gotoSheet')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('#gotoSheet')).toBeHidden();
  await page.locator('#readerNavBtn').focus();
  await expect.poll(async () => (await page.locator('#readerNavBtn').boundingBox())!.y).toBeGreaterThanOrEqual(0);
});

test('rotated 90, 180, 270 and cropped pages stay anchored within 1px', async ({ page, browserName }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const { errors, doc } = await book(page, 'turned.pdf', `turned-${browserName}`, () => [3, 20]);
  const worst: number[] = [];
  for (const n of [1, 2, 3, 4]) {
    await page.evaluate((p) => (window as any).MnfzReader.goPage(p), n);
    await expect(page.locator(`.page-wrap[data-page="${n}"] .word-box`).first()).toBeAttached();
    await page.waitForTimeout(300);
    worst.push(await anchorError(page, doc, n));
  }
  appendFileSync(BENCH, JSON.stringify({ browser: browserName, turned_and_cropped_anchor_error_px: worst }) + '\n');
  expect(Math.max(...worst)).toBeLessThanOrEqual(1);
  if (browserName === 'chromium') {
    await page.evaluate(() => (window as any).MnfzReader.goPage(1));
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${SHOTS}/1440x900_en_light_rotated_page.png` });
  }
  expect(errors).toEqual([]);
});
