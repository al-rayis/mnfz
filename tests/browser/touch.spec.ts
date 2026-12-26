import { expect, test, devices, Page } from '@playwright/test';
import { execFileSync } from 'child_process';
import { readFileSync } from 'fs';
import { fullyVisible, noOverflow, open, prepare, signIn } from './helpers';

/* Emulated phones and tablet: touch, coarse pointer and device pixel ratio. Not physical hardware. */
const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';
test.beforeAll(() => { execFileSync('.venv311/bin/python', ['tests/make_pdfs.py', '.test-pdfs']); });

async function book(page: Page, user: string) {
  await prepare(page);
  await signIn(page, user);
  const up = await (await page.request.post('/extract', { multipart: { file: { name: 'a.pdf', mimeType: 'application/pdf', buffer: readFileSync('.test-pdfs/annotated-320.pdf') } }, timeout: 60000 })).json();
  await open(page, `/?doc=${up.doc_id}&page=1`);
  await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached({ timeout: 30000 });
  return up;
}
const word = (page: Page, i: number) => page.locator(`.page-wrap[data-page="1"] .word-box[data-widx="${i}"]`);
/* A held finger, as pointer events (Playwright has no long-press gesture). */
async function hold(page: Page, i: number) {
  const box = (await word(page, i).boundingBox())!;
  const at = { pointerType: 'touch', pointerId: 7, clientX: box.x + box.width / 2, clientY: box.y + box.height / 2, bubbles: true, isPrimary: true };
  await word(page, i).dispatchEvent('pointerdown', at);
  await page.waitForTimeout(600);
  await word(page, i).dispatchEvent('pointerup', at);
}

for (const name of ['iPhone 13', 'Pixel 7', 'iPad (gen 7)']) {
  const { defaultBrowserType, ...device } = devices[name];
  test.describe(name, () => {
    test.use(device);

    test('hold to select, move the ends, add a note', async ({ page, browserName }) => {
      const up = await book(page, `touch-${name.replace(/\W/g, '')}-${browserName}`);
      await noOverflow(page);
      await page.waitForTimeout(1500);          // let the opening scroll and first renders settle
      await hold(page, 9);
      await expect(page.locator('.sel-handle')).toHaveCount(2);
      const end = page.getByRole('slider', { name: 'Selection end' });
      await end.press('ArrowRight');
      await end.press('ArrowRight');
      await expect(page.locator('.word-box.hl-red-preview')).toHaveCount(3);
      const handle = (await end.boundingBox())!;
      const target = (await word(page, 13).boundingBox())!;
      const finger = { pointerType: 'touch', pointerId: 9, bubbles: true, isPrimary: true };
      await end.dispatchEvent('pointerdown', { ...finger, clientX: handle.x + 22, clientY: handle.y + 22 }).catch(() => {});
      await end.dispatchEvent('pointermove', { ...finger, clientX: target.x + target.width / 2, clientY: target.y + target.height / 2 + 18 });
      await end.dispatchEvent('pointerup', finger);
      await expect(page.locator('.word-box.hl-red-preview')).toHaveCount(5);
      for (const h of await page.locator('.sel-handle').all()) {
        const b = (await h.boundingBox())!;
        expect(b.width).toBeGreaterThanOrEqual(44);
        expect(b.height).toBeGreaterThanOrEqual(44);
      }
      await page.getByRole('button', { name: 'Add note' }).click();
      await expect.poll(async () => (await (await page.request.get(`/api/notes?doc_id=${up.doc_id}`)).json()).notes
        .map((n: any) => [n.startIdx, n.endIdx, n.anchor_state])).toEqual([[9, 13, 'resolved']]);
      if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/${name.replace(/\W+/g, '-')}_touch_note.png` });
    });

    test('pinching zooms around the fingers, and the Page control is in reach', async ({ page, browserName }) => {
      await book(page, `pinch-${name.replace(/\W/g, '')}-${browserName}`);
      await page.waitForTimeout(1500);          // let the opening smooth scroll settle
      const before = (await word(page, 20).boundingBox())!;
      const mid = { x: before.x + before.width / 2, y: before.y + before.height / 2 };
      await page.locator('#viewer').evaluate((viewer, at) => {
        const send = (type: string, id: number, x: number) => viewer.dispatchEvent(new PointerEvent(type, { pointerType: 'touch', pointerId: id, clientX: x, clientY: at.y, bubbles: true }));
        send('pointerdown', 1, at.x - 30); send('pointerdown', 2, at.x + 30);
        send('pointermove', 1, at.x - 45); send('pointermove', 2, at.x + 45);
        send('pointerup', 1, at.x - 45); send('pointerup', 2, at.x + 45);
      }, mid);
      await expect.poll(() => page.evaluate(() => (window as any).MnfzReader.stats().zoom)).toBeCloseTo(1.5, 1);
      await expect(word(page, 20)).toBeAttached();
      await page.waitForTimeout(400);
      const after = (await word(page, 20).boundingBox())!;
      expect(Math.abs(after.y + after.height / 2 - mid.y)).toBeLessThan(12);
      const dock = page.locator('#npPageLbl');
      if (await dock.isVisible()) {
        await fullyVisible(page, '#npPageLbl');
        await dock.click();
        await expect(page.locator('#gotoSheet .goto-preview')).toContainText('of 320');
      }
    });
  });
}
