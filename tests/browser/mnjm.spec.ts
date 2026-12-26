import { expect, test } from '@playwright/test';
import { randomUUID } from 'crypto';
import { open, prepare, signIn } from './helpers';

const SHOTS = 'reviews/MNFZ_REDESIGN_REVIEW/screenshots/after';

for (const lang of ['en', 'ar']) {
  test(`Mnjm shows sources and lets the reader put ideas away and back (${lang})`, async ({ page, request, browserName }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await prepare(page, lang);
    await page.context().addCookies([{ name: 'mnfz_lang', value: lang, url: 'http://127.0.0.1:8765' }]);
    await signIn(page, `mnjm-${lang}-${browserName}`);
    const pdf = await (await page.request.get('/samples/en')).body();
    const up = await (await page.request.post('/extract', { multipart: { file: { name: 'welcome.pdf', mimeType: 'application/pdf', buffer: pdf } } })).json();
    const pending = await (await request.post('/api/agent/pair/start', { data: { agent_name: 'Study helper', scopes: ['books:read', 'mnjm:read', 'mnjm:suggest'] } })).json();
    await page.goto(`/pair/${pending.user_code}`);
    await page.locator('input[name=scope][value="mnjm:read"]').check();
    await page.locator('input[name=scope][value="mnjm:suggest"]').check();
    await page.locator('button[value=allow]').click();
    const token = (await (await request.post('/api/agent/pair/poll', { data: { device_code: pending.device_code } })).json()).access_token;
    const call = async (tool: string, args: object) => (await request.post(`/api/agent/tools/${tool}`, { headers: { Authorization: `Bearer ${token}` }, data: args })).json();
    const rules = await call('mnfz_get_ontology', {});
    const words = up.pages[0].words;
    const evidence = { doc_id: up.doc_id, page: 1, startIdx: 4, endIdx: 7, quote: words.slice(4, 8).map((w: any) => w.text).join(' ') };
    const saved = await call('mnfz_kg_upsert_entity', { request_id: randomUUID(), rules_version: rules.version, name: 'Calm reading', entity_type: 'Concept', summary: 'Fewer controls', evidence });
    expect(saved.ok, JSON.stringify(saved)).toBeTruthy();

    await open(page);
    await page.evaluate(() => (window as any).openKgModal());
    await page.locator('.kg-node').first().click();
    const sources = page.locator('#mjSources');
    await expect(sources).toContainText('Study helper');
    await expect(sources.locator('q')).toContainText(words[4].text);
    if (browserName === 'chromium') await page.screenshot({ path: `${SHOTS}/1440x900_${lang}_light_mnjm_sources.png` });
    await page.getByRole('button', { name: lang === 'ar' ? 'تجاهل' : 'Dismiss', exact: true }).first().click();
    await expect(page.locator('.kg-node')).toHaveCount(0);
    await page.locator('#mjHidden summary').click();
    await page.getByRole('button', { name: lang === 'ar' ? 'استعادة' : 'Restore' }).click();
    await expect(page.locator('.kg-node')).toHaveCount(1);
  });
}
