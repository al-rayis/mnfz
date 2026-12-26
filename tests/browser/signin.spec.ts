import { expect, test, Page } from '@playwright/test';
import { open, prepare } from './helpers';

/* The whole redirect round trip in a real browser. Only Google itself is stood in for. */
async function google(page: Page, sub: string, seen: URL[]) {
  await page.route('https://accounts.google.com/**', async (route) => {
    const url = new URL(route.request().url());
    seen.push(url);
    const back = `${url.searchParams.get('redirect_uri')}/#id_token=test.${url.searchParams.get('nonce')}.${sub}`;
    await route.fulfill({ contentType: 'text/html', body: `<script>location.replace(${JSON.stringify(back)})</script>` });
  });
}

test('sign in with Google, stay signed in, refuse a replay, sign out', async ({ page }, info) => {
  const seen: URL[] = [];
  const sub = `google-${info.project.name}-${Date.now()}`;
  const errors = await prepare(page);
  await google(page, sub, seen);
  await open(page, '/');
  await page.evaluate(() => (window as any).startGoogleLogin());
  await expect.poll(async () => (await page.request.get('/auth/me')).status(), { timeout: 20000 }).toBe(200);
  expect((await (await page.request.get('/auth/me')).json()).user.email).toBe(`${sub}@example.test`);
  expect(seen[0].searchParams.get('response_type')).toBe('id_token');
  expect(seen[0].searchParams.get('redirect_uri')).toBe('http://127.0.0.1:8765');
  await expect.poll(() => page.evaluate(() => (window as any).eval('isSignedIn()'))).toBeTruthy();
  expect(page.url()).not.toContain('id_token');
  await page.reload();
  await expect.poll(() => page.evaluate(() => (window as any).eval('isSignedIn()'))).toBeTruthy();

  const replay = await page.request.post('/auth/google', { data: { credential: `test.${seen[0].searchParams.get('nonce')}.${sub}` } });
  expect(replay.status()).toBe(401);
  await page.evaluate(() => (window as any).signOut());
  await expect.poll(async () => (await page.request.get('/auth/me')).status()).toBe(401);
  expect(errors.filter((e) => !/401/.test(e))).toEqual([]);
});

test('a slow "not signed in" reply cannot undo a sign-in, and a slow "signed in" cannot undo a sign-out', async ({ page }, info) => {
  const sub = `slow-${info.project.name}-${Date.now()}`;
  await prepare(page);
  await google(page, sub, []);
  await open(page, '/');
  let hold = false;
  await page.route('**/auth/me', async (route) => {
    if (!hold) return route.continue();
    const answered = await route.fetch();                 // the server answers now, the page hears it late
    await new Promise((done) => setTimeout(done, 1500));
    await route.fulfill({ response: answered }).catch(() => {});
  });
  hold = true;
  const signedIn = page.waitForResponse((r) => r.url().endsWith('/auth/google') && r.status() === 200);
  await page.evaluate(() => (window as any).startGoogleLogin());
  await signedIn;
  await page.waitForTimeout(2500);
  expect(await page.evaluate(() => (window as any).eval('isSignedIn()'))).toBeTruthy();
  await page.reload();
  await page.evaluate(() => (window as any).signOut());
  await page.waitForTimeout(2500);
  expect(await page.evaluate(() => (window as any).eval('isSignedIn()'))).toBeFalsy();
});
