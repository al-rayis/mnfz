import { expect, test, devices, Page } from '@playwright/test';
import { execFileSync } from 'child_process';
import { appendFileSync, readFileSync } from 'fs';
import { open, prepare, signIn } from './helpers';

/* The plan's raster budget: decoded page pixels held at once (4 bytes per pixel), sampled while scrolling. */
const OUT = 'reviews/MNFZ_REDESIGN_REVIEW/evidence/raster.jsonl';
test.beforeAll(() => { execFileSync('.venv311/bin/python', ['tests/make_pdfs.py', '.test-pdfs']); });

/* `pages` counts finished pages; `mib` counts every decoded pixel, including a page still arriving. */
const held = (page: Page) => page.evaluate(() => {
  const state = (window as any).eval('pageDOM');
  const images = [...document.querySelectorAll<HTMLImageElement>('.pdf-page-image')].filter((i) => i.getAttribute('src'));
  const canvases = [...document.querySelectorAll<HTMLCanvasElement>('.page-wrap canvas')].filter((c) => !(c.width === 300 && c.height === 150) && c.width > 0);
  const bytes = images.reduce((a, i) => a + i.naturalWidth * i.naturalHeight * 4, 0) + canvases.reduce((a, c) => a + c.width * c.height * 4, 0);
  const all = [...images, ...canvases].map((el) => state[Number((el.closest('.page-wrap') as HTMLElement).dataset.page)]);
  return { pages: all.filter((p) => p.rendered).length, arriving: all.filter((p) => !p.rendered).length, mib: bytes / 1048576 };
});

const CASES: [string, any, number, number][] = [
  ['iPhone 13', devices['iPhone 13'], 3, 24], ['Pixel 7', devices['Pixel 7'], 3, 24], ['iPad (gen 7)', devices['iPad (gen 7)'], 5, 48],
];
for (const [name, device, maxPages, maxMib] of CASES) {
  const { defaultBrowserType, ...options } = device;
  test.describe(name, () => {
    test.use(options);
    test(`stays within ${maxPages} pages and ${maxMib} MiB`, async ({ page, browserName }) => {
      test.setTimeout(120000);
      await prepare(page);
      await signIn(page, `raster-${name.replace(/\W/g, '')}-${browserName}`);
      const up = await (await page.request.post('/extract', { multipart: { file: { name: 'a.pdf', mimeType: 'application/pdf', buffer: readFileSync('.test-pdfs/annotated-320.pdf') } }, timeout: 60000 })).json();
      await open(page, `/?doc=${up.doc_id}&page=1`);
      await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached({ timeout: 30000 });
      let worst = { pages: 0, arriving: 0, mib: 0 };
      const sample = async () => { const now = await held(page); worst = { pages: Math.max(worst.pages, now.pages), arriving: Math.max(worst.arriving, now.arriving), mib: Math.max(worst.mib, now.mib) }; };
      for (let n = 2; n <= 40; n++) {
        await page.locator('#viewer').evaluate((v) => v.scrollBy({ top: v.clientHeight * 0.7, behavior: 'instant' as ScrollBehavior }));
        await page.waitForTimeout(160);
        await sample();
      }
      for (const n of [200, 3, 310]) {
        await page.evaluate((p) => (window as any).MnfzReader.goPage(p), n);
        await page.waitForTimeout(900);
        await sample();
      }
      appendFileSync(OUT, JSON.stringify({ device: name, browser: browserName, pages: worst.pages, arriving: worst.arriving, mib: Math.round(worst.mib * 10) / 10 }) + '\n');
      expect(worst.pages).toBeLessThanOrEqual(maxPages);
      expect(worst.mib).toBeLessThanOrEqual(maxMib);
      expect(worst.arriving).toBeLessThanOrEqual(2);                 // two decodes at once
    });
  });
}

/* Loading and releasing must agree on which pages belong in memory, or a page is fetched, dropped and fetched again. */
const IDLE: [string, any][] = [['iPhone 13', devices['iPhone 13']], ['iPad (gen 7)', devices['iPad (gen 7)']], ['desktop', { viewport: { width: 1440, height: 900 } }]];
for (const [name, device] of IDLE) {
  const { defaultBrowserType, ...options } = device;
  test.describe(`${name} idle`, () => {
    test.use(options);
    test('a page left alone stops downloading, also while audio plays elsewhere', async ({ page, browserName }) => {
      test.setTimeout(90000);
      await prepare(page);
      await signIn(page, `idle-${name.replace(/\W/g, '')}-${browserName}`);
      const up = await (await page.request.post('/extract', { multipart: { file: { name: 'a.pdf', mimeType: 'application/pdf', buffer: readFileSync('.test-pdfs/annotated-320.pdf') } }, timeout: 60000 })).json();
      let asked = 0;
      page.on('request', (r) => { if (r.url().includes('/page-image/')) asked++; });
      const settles = async (label: string) => {
        await page.waitForTimeout(4000);
        const before = asked;
        await page.waitForTimeout(3000);
        expect(asked - before, label).toBe(0);
      };
      await open(page, `/?doc=${up.doc_id}&page=1`);
      await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached({ timeout: 30000 });
      await settles('first page');
      await page.evaluate(() => (window as any).MnfzReader.goPage(40));
      await settles('middle of the book');
      await page.evaluate(() => (window as any).eval('currentPage = 5; isPlaying = true; flushVisiblePageQueue();'));
      await settles('audio on another page');
      const held = await page.evaluate(() => (window as any).eval('[..._visiblePages].every((n) => pageDOM[n].rendered) && pageDOM[5].rendered'));
      expect(held).toBeTruthy();
    });
  });
}

for (const [name, device] of IDLE) {
  const { defaultBrowserType, ...options } = device;
  test.describe(`${name} far pages`, () => {
    test.use(options);
    test('resume and jumps read the page that was asked for, not the one after it', async ({ page }) => {
      test.setTimeout(90000);
      await prepare(page);
      await open(page, '/');
      await page.locator('input[type=file][accept*=pdf]').first().setInputFiles('.test-pdfs/annotated-320.pdf');
      await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached({ timeout: 60000 });
      const seen = await page.evaluate(() => (window as any).eval(`(async () => {
        const seen = [], pause = (ms) => new Promise((r) => setTimeout(r, ms));
        window.generateAndPlay = (page, idx) => seen.push([page, idx, currentPage, speakable.length > 0 && speakMap.length > 0]);
        savedProgress = { page: 100, wordIdx: 5 };
        await resumePlayback();
        await pause(1500);
        await goToPage(200);
        await playFromWord(260, 3);
        isPlaying = false;
        return seen; })()`));
      expect(seen).toEqual([[100, 5, 100, true], [200, 0, 200, true], [260, 3, 260, true]]);
    });
  });
}
