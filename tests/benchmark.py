"""Matched-load comparison: original revision vs this branch. Local, synthetic, disposable storage.

    .venv311/bin/python tests/benchmark.py <baseline_port> <branch_port>
"""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

JS = r"""
const { chromium } = require('%(root)s/node_modules/@playwright/test');
const fs = require('fs');
(async () => {
  const base = 'http://127.0.0.1:%(port)s';
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, serviceWorkers: 'block' })).newPage();
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)(?!cdnjs\.cloudflare\.com)/, (r) => r.abort());
  let phase = 'load'; const seen = {}; const bytes = {};
  page.on('response', async (r) => {
    const u = new URL(r.url()); if (u.hostname !== '127.0.0.1') return;
    seen[phase] = (seen[phase] || 0) + 1;
    try { bytes[phase] = (bytes[phase] || 0) + (await r.body()).length; } catch (_) {}
  });
  const out = {};
  await page.goto(base + '/'); await page.waitForTimeout(3000);
  phase = 'open_book';
  await page.locator('#fileInput, input[type=file][accept*=pdf]').first().setInputFiles('%(root)s/.test-pdfs/annotated-320.pdf');
  await page.waitForSelector('.page-wrap[data-page="1"] .word-box', { state: 'attached', timeout: 90000 }); await page.waitForTimeout(3000);
  phase = 'three_notes';
  for (let i = 0; i < 3; i++) { await page.evaluate(() => window.eval('addQuickStickyNote(); stickyNotes[0].text = "n"; saveStickyNotes()')); await page.waitForTimeout(1200); }
  phase = 'idle_30s'; await page.waitForTimeout(30000);
  phase = 'scroll_60_pages';
  for (let n = 2; n <= 60; n++) { await page.evaluate((p) => document.querySelector(`.page-wrap[data-page="${p}"]`).scrollIntoView(), n); await page.waitForTimeout(120); }
  await page.waitForTimeout(2000);
  Object.assign(out, await page.evaluate(() => ({ word_nodes: document.querySelectorAll('.word-box').length,
    decoded_images: [...document.querySelectorAll('.pdf-page-image')].filter((i) => i.getAttribute('src')).length,
    dom_nodes: document.querySelectorAll('*').length, js_heap_bytes: performance.memory.usedJSHeapSize })));
  out.requests = seen; out.bytes = bytes;
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


def run(port: str) -> dict:
    script = ROOT / ".test-pdfs" / "bench.js"
    script.write_text(JS % {"root": ROOT, "port": port})
    done = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=250)
    if done.returncode:
        raise SystemExit(done.stderr[-1500:])
    return json.loads(done.stdout.strip().splitlines()[-1])


if __name__ == "__main__":
    result = {"baseline_a419b91": run(sys.argv[1]), "branch": run(sys.argv[2])}
    out = ROOT / "reviews/MNFZ_REDESIGN_REVIEW/evidence/load_comparison.json"
    out.write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
