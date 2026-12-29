import { test, expect, Page, Browser } from '@playwright/test';
import { execFileSync } from 'child_process';
import { prepare, signIn, noOverflow, SIZES } from './helpers';

const PDF = execFileSync(process.env.PYTHON || '.venv311/bin/python', ['-c', 'import sys; sys.path.insert(0, "."); from tests.make_pdfs import build; sys.stdout.buffer.write(build(3))'], { maxBuffer: 1e8 });
let n = 0;

async function person(browser: Browser, name: string, lang = 'en', theme = 'light', viewport = { width: 1280, height: 860 }) {
  const page = await (await browser.newContext({ viewport })).newPage();
  const errors = await prepare(page, lang, theme);
  await signIn(page, name);
  return { page, errors };
}
async function share(page: Page, title = 'Calm reading.pdf') {
  const doc = (await (await page.request.post('/extract', { multipart: { file: { name: title, mimeType: 'application/pdf', buffer: PDF } } })).json()).doc_id;
  const id = (await (await page.request.post('/api/together', { data: { doc_id: doc, mode: 'pages', may_share: true } })).json()).id;
  return { doc, id };
}
async function select(page: Page, from: number, to: number) {
  await page.locator(`.tg-words [data-i="${to}"]`).waitFor();
  await page.evaluate(([a, b]) => {
    const word = (i: number) => document.querySelector(`.tg-words [data-i="${i}"]`)!.firstChild!;
    const range = document.createRange();
    range.setStart(word(a), 0); range.setEnd(word(b), word(b).textContent!.length - 1);
    getSelection()!.removeAllRanges(); getSelection()!.addRange(range);
  }, [from, to]);
}

test('two people and an assistant read one page and see each other at once', async ({ browser, playwright, baseURL }) => {
  const tag = `tg${Date.now()}${n++}`;
  const ana = await person(browser, tag + 'a'), ben = await person(browser, tag + 'b');
  const { id } = await share(ana.page);
  await ana.page.goto('/together#' + id);
  // the invitation is made in the page and opened by someone else
  await ana.page.getByRole('button', { name: 'People' }).click();
  await ana.page.getByRole('button', { name: 'Make a link' }).click();
  const link = ana.page.getByLabel('Invite with a link');
  await expect(link).toBeVisible();
  const url = await link.inputValue();
  await ana.page.getByRole('button', { name: 'Done' }).click();
  await ben.page.goto(url);
  await expect(ben.page).toHaveURL(new RegExp('#' + id));

  // a real drag with the mouse picks the words
  const a = (await ana.page.locator('.tg-words [data-i="6"]').boundingBox())!, b = (await ana.page.locator('.tg-words [data-i="9"]').boundingBox())!;
  await ana.page.mouse.move(a.x + 1, a.y + a.height / 2);
  await ana.page.mouse.down();
  await ana.page.mouse.move(b.x + b.width - 1, b.y + b.height / 2, { steps: 6 });
  await ana.page.mouse.up();
  await ana.page.locator('.tg-pop').click();
  await ana.page.getByPlaceholder('What do you want to say?').fill('Is this <b>really</b> why?');
  await ana.page.getByRole('button', { name: 'Send', exact: true }).first().click();
  await expect(ben.page.getByText('Is this <b>really</b> why?')).toBeVisible({ timeout: 6000 });
  expect(await ben.page.locator('.tg-thread q').innerText()).toBe(await ana.page.locator('.tg-thread q').innerText());
  await expect(ben.page.locator('.tg-mark')).not.toHaveCount(0);

  // a half-typed reply survives news arriving
  await ben.page.locator('.tg-reply textarea').fill('I was about to say');

  // an assistant joins through the same approval page a real one uses
  const outside = await playwright.request.newContext({ baseURL });
  const pair = await (await outside.post('/api/agent/pair/start', { data: { agent_name: 'Reading helper' } })).json();
  await ben.page.context().newPage().then(async (p) => {
    await p.goto('/pair/' + pair.user_code);
    await p.locator('input[name=together]').check();
    await p.getByRole('button', { name: 'Allow this shared book only' }).click();
    await expect(p.getByText('Approved.')).toBeVisible();
    await p.close();
  });
  const token = (await (await outside.post('/api/agent/pair/poll', { data: { device_code: pair.device_code } })).json()).access_token;
  const tool = async (name: string, data: object) => (await outside.post('/api/agent/tools/' + name, { headers: { Authorization: 'Bearer ' + token }, data })).json();
  const read = await tool('mnfz_together_read', { book_id: id, page: 1 });
  await tool('mnfz_together_note', { request_id: crypto.randomUUID(), book_id: id, reply_to: read.notes[0].id, text: 'Because the page stays first.' });
  for (const p of [ana.page, ben.page]) {
    await expect(p.getByText('Because the page stays first.')).toBeVisible({ timeout: 6000 });
    await expect(p.locator('.tg-face.assistant').first()).toBeVisible();
  }
  await expect(ben.page.locator('.tg-reply textarea')).toHaveValue('I was about to say');
  await ben.page.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(ana.page.getByText('I was about to say')).toBeVisible({ timeout: 6000 });

  // news from another page offers a way there
  await ana.page.getByRole('button', { name: 'Next page' }).click();
  await ana.page.getByRole('button', { name: 'Write a note' }).click();
  await ana.page.getByPlaceholder('What do you want to say?').fill('Look here too');
  await ana.page.getByRole('button', { name: 'Send', exact: true }).first().click();
  await ben.page.getByRole('button', { name: 'Show' }).click({ timeout: 6000 });
  await expect(ben.page.getByText('Page 2 of 3')).toBeVisible();
  await expect(ben.page.getByText('Look here too')).toBeVisible();

  // removed: the page says so and stops asking
  await ana.page.getByRole('button', { name: 'People' }).click();
  await ana.page.locator('dialog .tg-row', { hasText: (tag + 'b').toUpperCase() }).first().getByRole('button', { name: 'Remove' }).click();
  await expect(ben.page.getByText('This shared book is not open to you any more.')).toBeVisible({ timeout: 12000 });
  expect([...ana.errors, ...ben.errors]).toEqual([]);
});

test('starting, reading only, Arabic, dark and every size', async ({ browser }) => {
  const tag = `tg${Date.now()}${n++}`;
  const ana = await person(browser, tag + 'a', 'ar', 'dark');
  await ana.page.request.post('/extract', { multipart: { file: { name: 'كتاب.pdf', mimeType: 'application/pdf', buffer: PDF } } });
  await ana.page.goto('/together');
  await ana.page.getByRole('button', { name: 'مشاركة كتاب' }).click();
  await ana.page.getByText('أشارك الصفحات بنفسي').click();
  await ana.page.getByRole('button', { name: 'إنشاء' }).click();
  await expect(ana.page.getByRole('alert')).not.toBeEmpty();                // the right to share must be confirmed
  await ana.page.getByText('يحق لي مشاركة هذه الصفحات').click();
  await ana.page.getByRole('button', { name: 'إنشاء' }).click();
  await expect(ana.page.locator('.tg-sheet img')).toBeVisible();
  await select(ana.page, 5, 8);
  await ana.page.locator('.tg-pop').click();
  await ana.page.getByPlaceholder('ماذا تريد أن تقول؟').fill('ملاحظة أولى');
  await ana.page.getByRole('button', { name: 'إرسال' }).first().click();
  await expect(ana.page.getByText('ملاحظة أولى')).toBeVisible();
  for (const [width, height] of SIZES) {
    await ana.page.setViewportSize({ width, height });
    await noOverflow(ana.page);
    if (process.env.SHOTS) await ana.page.screenshot({ path: `${process.env.SHOTS}/ar-${width}.png` });
  }
  const id = ana.page.url().split('#')[1];
  const token = (await (await ana.page.request.post(`/api/together/${id}/invite`, { data: { role: 'read' } })).json()).token;
  const ben = await person(browser, tag + 'b');
  await ben.page.goto('/together#join=' + token);
  await expect(ben.page.getByText('ملاحظة أولى')).toBeVisible();
  await expect(ben.page.getByRole('button', { name: 'Write a note' })).toBeHidden();
  await expect(ben.page.locator('.tg-reply')).toHaveCount(0);
  expect([...ana.errors, ...ben.errors]).toEqual([]);
});

test('a page nobody touches or looks at stops asking the server', async ({ browser }) => {
  const ana = await person(browser, `tg${Date.now()}${n++}`);
  const { id } = await share(ana.page);
  await ana.page.clock.install();
  let asked = 0;
  ana.page.on('request', (r) => { if (r.url().includes('/live')) asked++; });
  await ana.page.goto('/together#' + id);
  await expect(ana.page.locator('.tg-sheet img')).toBeVisible();
  // replies travel in real time, so the pretend clock moves in steps
  const pass = async (steps: number, ms: number) => { for (let i = 0; i < steps; i++) { await ana.page.clock.runFor(ms); await new Promise((r) => setTimeout(r, 60)); } };
  const resting = ana.page.getByText('Live updates are resting.');
  await pass(10, 3000);
  expect(asked).toBeGreaterThan(5);

  // alone: rests after a minute, and moving on the page asks once instead of starting the clock again
  await pass(12, 5000);
  await expect(resting).toBeVisible();
  let quiet = asked;
  await pass(5, 60_000);
  expect(asked).toBe(quiet);
  await ana.page.mouse.click(5, 300);
  await pass(6, 5000);
  expect(asked).toBe(quiet + 1);
  await ana.page.getByRole('button', { name: 'Continue' }).click();
  await expect(ana.page.getByText('Live', { exact: true })).toBeVisible();

  // with company: stays live, until nobody has touched it for three minutes
  const token = (await (await ana.page.request.post(`/api/together/${id}/invite`, { data: { role: 'write' } })).json()).token;
  const ben = await person(browser, `tg${Date.now()}${n++}`);
  await ben.page.goto('/together#join=' + token);
  await expect(ben.page.locator('.tg-sheet img')).toBeVisible();
  await pass(4, 8000);
  await ana.page.mouse.click(5, 300);
  await pass(12, 8000);
  await expect(resting).toBeHidden();
  await pass(12, 10_000);
  await expect(resting).toBeVisible();
  quiet = asked;
  await pass(5, 60_000);
  expect(asked).toBe(quiet);
});

test('the menu leads to it, and a phone can write a note by touch', async ({ browser }) => {
  const ana = await person(browser, `tg${Date.now()}${n++}`);
  await ana.page.goto('/');
  await expect(ana.page.locator('#menuTogether')).toHaveAttribute('href', '/together');
  await expect(ana.page.locator('#menuTogether')).not.toHaveAttribute('hidden', /.*/);
  const { id } = await share(ana.page);
  const phone = await (await browser.newContext({ viewport: { width: 390, height: 664 }, hasTouch: true, deviceScaleFactor: 3, storageState: await ana.page.context().storageState() })).newPage();
  const errors = await prepare(phone, 'en', 'light');
  await phone.goto('/together#' + id);
  await expect(phone.locator('.tg-sheet img')).toBeVisible();
  await select(phone, 5, 8);
  await phone.locator('.tg-pop').tap();
  await phone.getByPlaceholder('What do you want to say?').fill('From my phone');
  await phone.getByRole('button', { name: 'Send', exact: true }).first().tap();
  await expect(phone.getByText('From my phone')).toBeVisible();
  await noOverflow(phone);
  expect([...ana.errors, ...errors]).toEqual([]);
});
