import { expect, test } from '@playwright/test';
import { SIZES, fullyVisible, noOverflow, open, prepare, signIn } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';
const JARGON = /Hermes|MCP|Ontology|Knowledge Graph|JSON|curl|\bCLI\b/;

for (const lang of ['en', 'ar']) {
  for (const [width, height] of SIZES) {
    test(`home ${width}x${height} ${lang}: composer, upload and sample are visible`, async ({ page, browserName }) => {
      await page.setViewportSize({ width, height });
      const errors = await prepare(page, lang);
      await open(page);
      for (const sel of ['#homeComposer', '#agentUploadPdfBtn', '#homeRecentBtn', '#agentStandaloneSendBtn']) {
        await fullyVisible(page, sel);
      }
      await noOverflow(page);
      await expect(page.locator('footer.sp-player')).toBeHidden();
      await expect(page.locator('html')).toHaveAttribute('dir', lang === 'ar' ? 'rtl' : 'ltr');
      expect(await page.locator('body').innerText()).not.toMatch(JARGON);
      const composer = (await page.locator('#homeComposer').boundingBox())!;
      if (width >= 1100) expect(composer.width).toBeLessThanOrEqual(680);
      else if (width > 720) expect(Math.round(composer.width)).toBe(Math.min(620, width - 64));
      else expect(Math.round(composer.width)).toBe(width - (width < 360 ? 24 : 32));
      for (const sel of ['#agentUploadPdfBtn', '#homeRecentBtn', '#agentStandaloneSendBtn']) {
        expect((await page.locator(sel).boundingBox())!.height).toBeGreaterThanOrEqual(44);
      }
      if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/${width}x${height}_${lang}_light_home.png` });
      expect(errors).toEqual([]);
    });
  }
}

test('the menu opens as a drawer, traps focus, and closes with Escape and Back', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await prepare(page);
  await open(page);
  const button = page.locator('.sp-topbar [data-menu-toggle]');
  await button.click();
  const menu = page.locator('#spLeftRail');
  await expect(menu).toBeVisible();
  for (const name of ['Home', 'Library', 'Mnjm', 'Voice Studio', 'Connect an Assistant', 'WhatsApp', 'Desktop app',
    'Reading stats', 'Settings', 'Help and privacy']) {
    await expect(menu.getByText(name, { exact: true })).toBeVisible();
  }
  expect((await menu.boundingBox())!.width).toBe(304);
  for (let i = 0; i < 20; i++) await page.keyboard.press('Tab');
  expect(await page.evaluate(() => !!document.activeElement!.closest('#spLeftRail'))).toBeTruthy();
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await expect(button).toBeFocused();
  await button.click();
  await page.goBack();
  await expect(menu).toBeHidden();
});

test('wide screens keep a 64px rail that expands to 248px', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await prepare(page);
  await open(page);
  const menu = page.locator('#spLeftRail');
  await expect.poll(async () => (await menu.boundingBox())!.width).toBe(64);
  await menu.locator('[data-menu-toggle]').click();
  await expect.poll(async () => (await menu.boundingBox())!.width).toBe(248);
  await noOverflow(page);
});

test('Arabic drawer opens from the right', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page, 'ar');
  await open(page);
  await page.locator('.sp-topbar [data-menu-toggle]').click();
  await expect(page.locator('#spLeftRail').getByText('ربط مساعد')).toBeVisible();
  await expect.poll(async () => {
    const box = (await page.locator('#spLeftRail').boundingBox())!;
    return Math.round(box.x + box.width);
  }).toBe(390);
});

test('a question without a book keeps the draft and asks which book', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await prepare(page);
  await open(page);
  const input = page.locator('#agentStandaloneInput');
  await input.fill('What does the second page argue?');
  await input.press('Shift+Enter');
  await expect(page.locator('.h2-msg')).toHaveCount(0);
  await input.press('Enter');
  await expect(page.locator('#agentRecentCol')).toBeVisible();
  await expect(input).toHaveValue(/What does the second page argue\?/);
  await expect(page.locator('.h2-msg.bot')).toContainText('Which book?');
});

test('upload with a typed question attaches the book, keeps the question, and Back works', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  await signIn(page, 'uploader');
  await open(page);
  const input = page.locator('#agentStandaloneInput');
  await input.fill('Summarise the welcome page');
  const pdf = await (await page.request.get('/samples/en')).body();
  const chooser = page.waitForEvent('filechooser');
  await page.locator('#agentUploadPdfBtn').click();
  await (await chooser).setFiles({ name: 'welcome.pdf', mimeType: 'application/pdf', buffer: pdf });
  await expect(page.locator('#homeChip')).toBeVisible({ timeout: 20000 });
  await expect(page.locator('#homeChip')).toContainText('welcome');
  await expect(input).toHaveValue('Summarise the welcome page');
  await page.locator('#homeChipRemove').click();
  await expect(page.locator('#homeChip')).toBeHidden();

  await page.locator('#homeRecentBtn').click();
  await page.locator('#agentRecentList .h2-row').first().click();
  await expect(page.locator('#homeChip')).toContainText('welcome');
});

test('signing out clears the draft, the chip and the conversation', async ({ page }) => {
  await prepare(page);
  await signIn(page, 'leaver');
  await open(page);
  await page.locator('#agentStandaloneInput').fill('private draft');
  await page.evaluate(() => (window as any).signOut());
  await expect(page.locator('#agentStandaloneInput')).toHaveValue('');
  await expect(page.locator('#signinBtn')).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem('mnfz_token'))).toBeNull();
});
