import { expect, test } from '@playwright/test';
import { fullyVisible, noOverflow, open, prepare } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';

async function sample(page: any, lang: string) {
  await page.evaluate((l: string) => (window as any).loadSamplePdf(l), lang);
  await expect(page.locator('.page-wrap[data-page="1"] .word-box').first()).toBeAttached({ timeout: 30000 });
}

for (const lang of ['en', 'ar']) {
  test(`spoken words are highlighted and keep playing from Home (${lang})`, async ({ page, browserName }) => {
    test.skip(browserName !== 'chromium', 'headless WebKit has no audio output here');
    test.setTimeout(90000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await prepare(page, lang);
    await open(page);
    await sample(page, lang);
    await page.locator('#playMain').click();
    const lit = page.locator('.word-box.hl-word');
    await expect(lit.first()).toBeAttached({ timeout: 45000 });
    const first = await lit.first().getAttribute('data-widx');
    await expect.poll(() => lit.first().getAttribute('data-widx').catch(() => first), { timeout: 20000 }).not.toBe(first);
    await page.evaluate(() => (window as any).showLibraryHome());
    await expect(page.locator('#returnBar')).toBeVisible();
    // Highlighting keeps advancing while Home is shown (chunk boundaries briefly pause the element).
    const word = () => page.evaluate(() => document.querySelector('.word-box.hl-word')?.getAttribute('data-widx') || '');
    const before = await word();
    await expect.poll(word, { timeout: 20000 }).not.toBe(before);
    expect(await page.evaluate(() => (window as any).eval('isPlaying'))).toBeTruthy();
    await page.locator('#returnOpen').click();
    await expect(page.locator('body')).toHaveClass(/reader-active/);
  });
}

const views: [string, number, number][] = [['landscape phone', 844, 390], ['keyboard open', 390, 420], ['200 percent zoom', 720, 450], ['small landscape', 568, 320]];
for (const [name, width, height] of views) {
  test(`home stays usable: ${name}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await prepare(page);
    await open(page);
    await page.locator('#agentStandaloneInput').focus();
    await page.locator('#agentStandaloneSendBtn').scrollIntoViewIfNeeded();
    for (const sel of ['#agentStandaloneInput', '#agentUploadPdfBtn', '#agentStandaloneSendBtn']) await fullyVisible(page, sel);
    await noOverflow(page);
  });
}

test('large text does not clip the header or composer, and reduced motion is respected', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await prepare(page);
  await open(page);
  await page.addStyleTag({ content: '.h2-btn, .h2-intro h1, .h2-composer textarea, .appmenu button { font-size: 200% !important; line-height: 1.3 !important; }' });
  await noOverflow(page);
  for (const sel of ['#agentUploadPdfBtn', '#agentStandaloneSendBtn', '.sp-topbar [data-menu-toggle]']) await fullyVisible(page, sel);
  await page.locator('.sp-topbar [data-menu-toggle]').click();
  expect(await page.locator('#spLeftRail').evaluate((n) => parseFloat(getComputedStyle(n).transitionDuration))).toBeLessThan(0.001);
});

for (const theme of ['light', 'warm', 'dark']) {
  for (const lang of ['en', 'ar']) {
    for (const [width, height] of [[390, 844], [1440, 900]]) {
      test(`reader capture ${width} ${lang} ${theme}`, async ({ page, browserName }) => {
        test.skip(browserName !== 'chromium', 'one engine is enough for the gallery');
        await page.setViewportSize({ width, height });
        const errors = await prepare(page, lang, theme === 'dark' ? 'dark' : 'light');
        await open(page);
        await sample(page, lang);
        if (theme === 'warm') await page.evaluate(() => (window as any).MnfzReader.paper('warm'));
        await page.waitForTimeout(600);
        await noOverflow(page);
        await page.screenshot({ path: `${SHOTS}/${width}x${height}_${lang}_${theme}_reader.png` });
        expect(errors).toEqual([]);
      });
    }
  }
}
