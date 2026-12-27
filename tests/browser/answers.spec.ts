import { expect, test, Page, APIRequestContext } from '@playwright/test';
import { execFileSync } from 'child_process';
import { randomUUID } from 'crypto';
import { readFileSync } from 'fs';
import { fullyVisible, noOverflow, open, prepare, signIn } from './helpers';

const PDFS = '.test-pdfs/scenarios';
test.beforeAll(() => { execFileSync('.venv311/bin/python', ['tests/make_scenarios.py', PDFS]); });

const T = {
  en: { file: 'How we remember.pdf', ask: 'YouTube videos for this section', panel: 'Answers to my notes', read: /Read answer/, keep: 'Keep', dismiss: 'Dismiss', kept: 'Kept', save: 'Save as a document',
    copy: 'Copy request for your assistant', none: /No connected assistant/, group: 'Start here', answer: 'These two explain the idea well.', layer: 'Assistant notes' },
  ar: { file: 'الطاقة الشمسية.pdf', ask: 'فيديوهات عن هذا القسم', panel: 'إجابات ملاحظاتي', read: /قراءة الإجابة/, keep: 'احتفاظ', dismiss: 'تجاهل', kept: 'محفوظة', save: 'حفظ كمستند',
    copy: 'نسخ الطلب للمساعد', none: /لا يوجد مساعد مرتبط/, group: 'ابدأ هنا', answer: 'هذان المقطعان يشرحان الفكرة بوضوح.', layer: 'ملاحظات المساعد' },
};

async function assistant(page: Page, request: APIRequestContext, name: string) {
  const pending = await (await request.post('/api/agent/pair/start', { data: { agent_name: name, scopes: ['books:read', 'notes:read', 'annotations:suggest'] } })).json();
  await page.goto(`/pair/${pending.user_code}`);
  for (const scope of ['notes:read', 'annotations:suggest']) await page.locator(`input[name=scope][value="${scope}"]`).check();
  await page.locator('button[value=allow]').click();
  const token = (await (await request.post('/api/agent/pair/poll', { data: { device_code: pending.device_code } })).json()).access_token;
  return async (tool: string, args: object) => (await request.post(`/api/agent/tools/${tool}`, { headers: { Authorization: `Bearer ${token}` }, data: args })).json();
}

async function book(page: Page, user: string, lang: 'en' | 'ar') {
  await prepare(page, lang);
  await page.context().addCookies([{ name: 'mnfz_lang', value: lang, url: test.info().project.use.baseURL! }]);
  await signIn(page, user);
  const up = await (await page.request.post('/extract', { multipart: { file: { name: T[lang].file, mimeType: 'application/pdf', buffer: readFileSync(`${PDFS}/${T[lang].file}`) } } })).json();
  const quote = up.pages[0].words.slice(5, 9).map((w: any) => w.text).join(' ');
  await page.request.post('/api/notes/sync', { data: { doc_id: up.doc_id, notes: [
    { id: `sn_${user}`, doc_id: up.doc_id, page: 1, startIdx: 5, endIdx: 8, quote, text: T[lang].ask, ts: Date.now() },
    { id: `sn_${user}_2`, doc_id: up.doc_id, page: 1, startIdx: 14, endIdx: 16, quote: up.pages[0].words.slice(14, 17).map((w: any) => w.text).join(' '), text: '', ts: Date.now() }] } });
  return up.doc_id as string;
}

const links = (group: string) => [
  { title: 'First <b>video</b>', url: 'https://www.youtube.com/watch?v=one', kind: 'video', group, why: 'Short' },
  { title: 'Paper', url: 'https://example.org/paper', kind: 'paper' }];

for (const lang of ['en', 'ar'] as const) for (const [width, height] of [[1440, 900], [390, 844]] as const) {
  test(`a visit answers under the reader's note and collects everything (${lang} ${width})`, async ({ page, request, browserName }) => {
    await page.setViewportSize({ width, height });
    const user = `answers-${lang}-${width}-${browserName}`, s = T[lang], errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    const doc = await book(page, user, lang);
    const call = await assistant(page, request, 'Study helper');
    await open(page, `/?doc=${doc}&page=1`);
    await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 });

    const seen = await call('mnfz_read_notes', { doc_id: doc });
    expect(seen.items.map((i: any) => [i.kind, i.note])).toEqual([['note', s.ask], ['highlight', '']]);
    const saved = await call('mnfz_answer_note', { request_id: randomUUID(), doc_id: doc, note_id: `sn_${user}`, text: s.answer, resources: links(s.group) });
    expect(saved.ok, JSON.stringify(saved)).toBeTruthy();
    await page.evaluate(() => (window as any).MnfzSync.flush());

    if (width === 390) await page.locator('.note-tab.answered').click();
    const card = page.locator(`.note-card[data-note="sn_${user}"]`);
    await expect(card.locator('textarea')).toHaveValue(s.ask);            // the reader's words are untouched
    await expect(card.locator('.an-short')).toHaveText(s.answer);
    await expect(page.locator('.note-card.assistant')).toHaveCount(0);     // inside the note, not a second card
    await noOverflow(page);
    await card.getByRole('button', { name: s.read }).click();

    const panel = page.getByRole('dialog', { name: s.panel });
    await expect(panel).toBeVisible();
    await fullyVisible(page, '#answersSheet');
    await noOverflow(page);
    await expect(panel.getByRole('heading', { name: s.group })).toBeVisible();
    const link = panel.getByRole('link', { name: 'First <b>video</b>' });  // shown as text, never as markup
    await expect(link).toHaveAttribute('href', 'https://www.youtube.com/watch?v=one');
    await expect(link).toHaveAttribute('rel', /noopener/);

    const [file] = await Promise.all([page.waitForEvent('download'), panel.getByRole('button', { name: s.save }).click()]);
    expect(file.suggestedFilename()).toContain(s.file.replace('.pdf', ''));
    const html = readFileSync((await file.path())!, 'utf8');
    for (const part of [s.ask, s.answer, 'https://example.org/paper', '&lt;b&gt;video', `lang="${lang}"`]) expect(html).toContain(part);
    expect(html).not.toContain('<b>video');
    expect(html).not.toMatch(/<script/i);

    await panel.getByRole('button', { name: s.keep, exact: true }).click();
    await expect(panel.locator('.an-by')).toContainText(s.kept);
    await panel.getByRole('button', { name: s.dismiss, exact: true }).click();
    await expect(panel.locator('.an-answer')).toHaveCount(0);
    await page.keyboard.press('Escape');
    await expect(page.locator('.an-preview')).toHaveCount(0);
    await expect(card.locator('textarea')).toHaveValue(s.ask);
    expect(errors).toEqual([]);
  });
}

test('the request to copy says when no assistant may read the notes', async ({ page, browserName }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const doc = await book(page, `answers-none-${browserName}`, 'en');
  await open(page, `/?doc=${doc}&page=1`);
  await expect(page.locator('.word-box').first()).toBeAttached({ timeout: 30000 });
  await page.keyboard.press('g');
  await page.locator('#gotoAnswers').click();
  const panel = page.getByRole('dialog', { name: T.en.panel });
  await panel.getByRole('button', { name: T.en.copy }).click();
  await expect(panel.getByRole('textbox')).toHaveValue(/visit my book “How we remember”/);
  await expect(panel).toContainText(T.en.none);
  await panel.getByRole('button', { name: 'Connect an Assistant' }).click();
  await expect(page.locator('#agentGatewayModalOverlay')).toBeVisible();
});

test('hiding assistant notes hides answers, and a deleted note leaves its answer behind', async ({ page, request, browserName }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const user = `answers-hide-${browserName}`;
  const doc = await book(page, user, 'en');
  const call = await assistant(page, request, 'Study helper');
  const saved = await call('mnfz_answer_note', { request_id: randomUUID(), doc_id: doc, note_id: `sn_${user}`, text: 'Kept words', resources: links('Start here') });
  await open(page, `/?doc=${doc}&page=1&note=${saved.id}`);              // a link to the answer opens the note it belongs to
  await expect(page.locator('.an-preview')).toHaveCount(1, { timeout: 30000 });
  await page.mouse.move(700, 4);
  await page.locator('#readerNavBtn').click();
  await page.getByRole('checkbox', { name: T.en.layer }).uncheck();
  await expect(page.locator('.an-preview')).toHaveCount(0);
  await page.getByRole('checkbox', { name: T.en.layer }).check();
  await expect(page.locator('.an-preview')).toHaveCount(1);
  await page.keyboard.press('Escape');
  await page.locator(`.note-card[data-note="sn_${user}"]`).getByRole('button', { name: 'Delete' }).click();
  const left = page.locator('.note-card.assistant');
  await expect(left).toContainText('Kept words');
  await expect(left.getByRole('link', { name: 'Paper' })).toBeVisible();
});
