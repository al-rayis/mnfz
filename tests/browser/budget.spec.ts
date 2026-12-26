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
