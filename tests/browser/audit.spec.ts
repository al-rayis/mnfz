import { expect, test, Page } from '@playwright/test';
import { appendFileSync, mkdirSync } from 'fs';
import { open, prepare, signIn } from './helpers';

/* Every screen and dialog, both languages: internal words, untranslated text, unlabelled controls, sideways overflow. */
const OUT = 'reviews/MNFZ_REDESIGN_REVIEW/evidence/audit.jsonl';
const DEV = /\b(Hermes|Ontology|Knowledge Graph|MCP|JSON[- ]?RPC|JSON|curl|CLI|API|SHA|webhook|endpoint|localhost|bearer|token)\b|أنطولوجيا/i;
/* Latin text that belongs on an Arabic screen: brands, file and format names, keys, and voice or model names. */
const LATIN_OK = /^(Mnfz|Mnjm|PDF|EN|AR|Google( Drive)?|WhatsApp|ChatGPT|Claude|macOS|Windows|Mac|Piper|Kokoro|Azure|OK|URL|A4|LINK|[A-Z0-9]{6}|Gemini|OpenAI|AI|MP3|WAV|Markdown|CSV|SM|M3|SVG|Esc|Ctrl|Shift|Alt|Enter|Tab|Space|English)$/i;

const SCREENS: [string, string][] = [
  ['home', ''], ['menu', "document.querySelector('.sp-topbar [data-menu-toggle]').click()"],
  ['library', 'openMyFiles()'], ['skipped', 'openSkippedModal()'], ['trust', "openTrustModal('privacy')"],
  ['access', 'openAccessPanel()'], ['auth', 'openAuthModal()'], ['voice-profile', 'openVoiceCloneModal()'],
  ['mindmap', 'openMindMapModal()'], ['stats', 'openStatsModal()'], ['study', 'toggleStudyBuddy(true)'],
  ['study-settings', 'toggleStudyBuddy(true); toggleStudyBuddyConfig()'], ['layers', 'toggleLayersDrawer(true)'],
  ['whatsapp', 'openWhatsappConnectModal()'], ['connect', 'openAgentGatewayModal()'], ['mnjm', "openKgModal('graph')"], ['answers', 'window.MnfzAnswers.open()'],
  ['mnjm-rules', "openKgModal('ontology')"], ['mnjm-brief', "openKgModal('brief')"], ['memos', 'openNotesPanel()'],
  ['speed', 'toggleRatePopover()'], ['progress', 'toggleProgressStyle()'], ['goto', "window.MnfzReader && document.getElementById('readerNavBtn').click()"],
  ['inspector', 'toggleRightInspector()'], ['sentence', 'MnfzReading.select(1, 6)'], ['text-view', "MnfzReading.setView('text')"],
  ['comfort', "document.getElementById('comfortBtn').click()"], ['drawing', "activateRadialTool('up')"], ['player', 'toggleBottomPlayerReveal()'], ['pen', 'togglePenMode(true)'],
];

async function inspect(page: Page) {
  return page.evaluate(([devSource, okSource]) => {
    const dev = new RegExp(devSource, 'i'), ok = new RegExp(okSource, 'i');
    const shown = (el: Element) => {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height || r.right <= 0 || r.left >= innerWidth) return false;
      if (r.bottom <= 0 || r.top >= innerHeight) {        // below the fold of a scrolling panel still counts
        let scrolls = false;
        for (let n: Element | null = el.parentElement; n && !scrolls; n = n.parentElement) scrolls = n.scrollHeight > n.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(n).overflowY);
        if (!scrolls) return false;
      }
      for (let n: Element | null = el; n; n = n.parentElement) {
        const s = getComputedStyle(n);
        if (s.visibility === 'hidden' || s.display === 'none' || Number(s.opacity) === 0 || n.hasAttribute('inert')) return false;
      }
      return true;
    };
    const skip = '.page-wrap,.word-box,#viewer .word-layer,.lib-title,.book-title,.space-doc-name,.rd-quote,.tv-col .s,#homeResume h2,.rd-last,code,pre,kbd,select option,#userName,.um-email';
    const texts = new Set<string>();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const el = n.parentElement!;
      if (el.closest(skip) || el.closest('script,style,svg') || !shown(el)) continue;
      const t = (n.textContent || '').trim();
      if (t) texts.add(t);
    }
    document.querySelectorAll('[placeholder],[title],[aria-label]').forEach((el) => {
      if (el.closest(skip) || !shown(el)) return;
      for (const a of ['placeholder', 'title', 'aria-label']) { const v = (el.getAttribute(a) || '').trim(); if (v) texts.add(v); }
    });
    const unnamed: string[] = [];
    document.querySelectorAll('button,a[href],input:not([type=hidden]),select,textarea,[role=button],[role=slider]').forEach((el) => {
      if (!shown(el) || el.closest('.page-wrap')) return;
      const e = el as HTMLInputElement;
      const name = el.getAttribute('aria-label') || el.getAttribute('title') || (el as HTMLElement).innerText?.trim()
        || el.getAttribute('aria-labelledby') || (e.labels && e.labels[0]?.textContent?.trim()) || el.getAttribute('placeholder')
        || el.querySelector('img[alt]')?.getAttribute('alt') || (e.type === 'submit' || e.type === 'button' ? e.value : '');
      if (!name) unnamed.push(`${el.tagName.toLowerCase()}#${el.id}.${String(el.className).slice(0, 40)}`);
    });
    const arabic = document.documentElement.lang === 'ar';
    const english = arabic ? [...texts].filter((t) => (t.replace(/LINK-[A-Z0-9]+/g, '').match(/[A-Za-z][A-Za-z'’-]{1,}/g) || []).some((w) => !ok.test(w))) : [];
    return { dev: [...texts].filter((t) => dev.test(t)), english, unnamed,
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
  }, [DEV.source, LATIN_OK.source]);
}

test.beforeAll(() => { mkdirSync('reviews/MNFZ_REDESIGN_REVIEW/evidence', { recursive: true }); });
for (const lang of ['en', 'ar']) {
  for (const [width, height] of [[390, 844], [1440, 900]]) {
    test(`audit ${lang} ${width}`, async ({ page, browserName }) => {
      test.skip(browserName !== 'chromium', 'text and labels do not differ by engine');
      test.setTimeout(240000);
      await page.setViewportSize({ width, height });
      await prepare(page, lang);
      await signIn(page, `audit-${lang}-${width}`);
      const pdf = await (await page.request.get(`/samples/${lang}`)).body();
      const up = await (await page.request.post('/extract', { multipart: { file: { name: 'Mnfz.pdf', mimeType: 'application/pdf', buffer: pdf } } })).json();
      const found: any[] = [];
      for (const [name, script] of SCREENS) {
        const reading = !['home', 'menu', 'library', 'auth', 'connect', 'whatsapp'].includes(name);
        await open(page, reading ? `/?doc=${up.doc_id}&page=1` : '/');
        if (reading) await expect(page.locator('body:not(.text-view) .word-box, .tv-col .w').first())      // the reader keeps the chosen view
          .toBeAttached({ timeout: 30000 });
        await page.waitForTimeout(350);
        if (script) await page.evaluate((code) => { try { (window as any).eval(code); } catch (e) { return String(e); } return ''; }, script);
        await page.waitForTimeout(500);
        const result = await inspect(page);
        const row = { lang, width, screen: name, ...result };
        appendFileSync(OUT, JSON.stringify(row) + '\n');
        if (result.dev.length || result.english.length || result.unnamed.length || result.overflow > 1) found.push(row);
      }
      expect(found).toEqual([]);
    });
  }
}
