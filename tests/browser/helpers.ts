import { expect, Page } from '@playwright/test';

export const SIZES: [number, number][] = [[320, 568], [375, 812], [390, 844], [430, 932], [768, 1024], [1024, 768], [1440, 900]];

export async function prepare(page: Page, lang = 'en', theme = 'light') {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  // Browsers under test never reach the public internet.
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)(?!cdnjs\.cloudflare\.com)/, (r) => r.abort());
  await page.addInitScript(([l, t]) => {
    if (!sessionStorage.getItem('seeded')) {
      localStorage.setItem('mnfz-ui-lang', l);
      localStorage.setItem('mnfz-m3-theme', t);
      sessionStorage.setItem('seeded', '1');
    }
  }, [lang, theme]);
  return errors;
}

export async function open(page: Page, path = '/') {
  await page.goto(path);
  await page.waitForFunction(() => !!(window as any).MnfzShell);
}

export async function signIn(page: Page, user: string) {
  const res = await page.request.get(`/__test__/login?user=${user}`);
  expect(res.ok()).toBeTruthy();
  await page.addInitScript(([name]) => {
    localStorage.setItem('mnfz_user', JSON.stringify({ id: name.id, name: name.user, email: name.user + '@example.test' }));
  }, [{ id: (await res.json()).id, user }]);
}

export async function noOverflow(page: Page) {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(extra, 'horizontal overflow').toBeLessThanOrEqual(0);
}

export async function fullyVisible(page: Page, selector: string) {
  const box = await page.locator(selector).boundingBox();
  const size = page.viewportSize()!;
  expect(box, selector).not.toBeNull();
  expect(box!.x, `${selector} left`).toBeGreaterThanOrEqual(-0.5);
  expect(box!.y, `${selector} top`).toBeGreaterThanOrEqual(-0.5);
  expect(box!.x + box!.width, `${selector} right`).toBeLessThanOrEqual(size.width + 0.5);
  expect(box!.y + box!.height, `${selector} bottom`).toBeLessThanOrEqual(size.height + 0.5);
}
