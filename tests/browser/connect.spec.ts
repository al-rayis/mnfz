import { expect, test } from '@playwright/test';
import { noOverflow, open, prepare, signIn } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';

async function openConnect(page: any) {
  await page.locator('.sp-topbar [data-menu-toggle]').click();
  await page.locator('#agentConnectOthersBtn').click();
  await expect(page.locator('#agentGatewayModalOverlay')).toBeVisible();
}

test('copying gives exactly the public address, or a selectable field when the clipboard is blocked', async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await prepare(page);
  await signIn(page, 'connector');
  await open(page);
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: (t: string) => { (window as any).copied = t; return Promise.resolve(); } } }));
  await openConnect(page);
  await page.getByRole('button', { name: 'Copy Mnfz address' }).click();
  expect(await page.evaluate(() => (window as any).copied)).toBe(`${baseURL}/mcp`);
  await expect(page.locator('.cn-status')).toContainText('Copied. Paste in connection settings.');
  await noOverflow(page);
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: () => Promise.reject(new Error('blocked')) } }));
  await page.getByRole('button', { name: 'Copy Mnfz address' }).click();
  const field = page.locator('input[aria-label="Mnfz address"]');
  expect(await field.evaluate((f: HTMLInputElement) => [f.readOnly, f.dir, f.value.slice(f.selectionStart!, f.selectionEnd!)])).toEqual([true, 'ltr', `${baseURL}/mcp`]);
});

test('a text-only chat: nothing is saved until the reader ticks rows and saves', async ({ page, browserName }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  await signIn(page, `briefer-${browserName}`);
  await open(page);
  await openConnect(page);
  await page.getByRole('button', { name: 'I only have a chat box' }).click();
  await page.getByRole('textbox', { name: 'Paste the reply here' }).fill('- [Concept] Calm pages: Fewer controls\n- [Claim] Skip me: no\nhello there');
  await page.getByRole('button', { name: 'Review changes' }).click();
  await expect(page.locator('.cn-list input[type=checkbox]')).toHaveCount(2);
  const before = await (await page.request.get('/api/kg/graph')).json();
  expect(before.graph.total_entities).toBe(0);
  await page.locator('.cn-list input[type=checkbox]').nth(1).uncheck();
  await page.getByRole('button', { name: 'Save selected' }).click();
  await expect(page.locator('.cn-status')).toContainText('Saved 1');
  const after = await (await page.request.get('/api/kg/graph')).json();
  expect(after.graph.entities.map((e: any) => e.name)).toEqual(['Calm pages']);
});

for (const lang of ['en', 'ar']) {
  test(`pairing, approval and disconnect in ${lang}`, async ({ page, request, browserName }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await prepare(page, lang);
    await page.context().addCookies([{ name: 'mnfz_lang', value: lang, url: 'http://127.0.0.1' }]);
    await signIn(page, `pair-${lang}-${browserName}`);
    const pdf = await (await page.request.get('/samples/en')).body();
    const upload = await page.request.post('/extract', { multipart: { file: { name: 'welcome.pdf', mimeType: 'application/pdf', buffer: pdf } } });
    expect(upload.ok()).toBeTruthy();
    const started = await request.post('/api/agent/pair/start', { data: { agent_name: 'Study helper', scopes: ['books:read', 'annotations:suggest'] } });
    if (started.status() === 429) test.skip(true, 'pairing rate limit reached in this server run');
    const pair = await started.json();
    await page.goto(`/pair/${pair.user_code}`);
    await expect(page.locator('html')).toHaveAttribute('dir', lang === 'ar' ? 'rtl' : 'ltr');
    await noOverflow(page);
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/375x812_${lang}_light_approval.png` });
    await page.locator('input[name=scope][value="annotations:suggest"]').check();
    await page.locator('button[value=allow]').click();
    await expect(page.locator('h1')).toHaveText(lang === 'ar' ? 'تمت الموافقة. عُد إلى المساعد.' : 'Approved. Return to your assistant.');
    const polled = await (await request.post('/api/agent/pair/poll', { data: { device_code: pair.device_code } })).json();
    expect(polled.access_token).toContain('mnfz_at_');
    const headers = { Authorization: `Bearer ${polled.access_token}` };
    expect((await request.post('/api/agent/tools/mnfz_list_workspaces', { headers, data: {} })).ok()).toBeTruthy();

    await open(page);
    await openConnect(page);
    await expect(page.locator('.cn-card')).toContainText('Study helper');
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/375x812_${lang}_light_connections.png` });
    await page.locator('.cn-card .h2-btn').first().click();
    await page.getByRole('button', { name: lang === 'ar' ? 'قطع الاتصال' : 'Disconnect', exact: true }).click();
    await expect(page.locator('#agentGatewayModalOverlay')).toContainText(lang === 'ar' ? 'لا يوجد مساعد مرتبط.' : 'No assistants are connected.');
    await expect(page.locator('.cn-card')).toHaveCount(0);
    expect((await request.post('/api/agent/tools/mnfz_list_workspaces', { headers, data: {} })).status()).toBe(401);
  });
}
