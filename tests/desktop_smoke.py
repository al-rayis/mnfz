"""Desktop smoke: stage exactly what the macOS/Windows builds ship, run the private server, drive it in a browser.

    .venv311/bin/python tests/desktop_smoke.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOKEN = "desktop-smoke-token-0123456789abcdef0123456789"
BROWSER = r"""
const { webkit } = require('%(root)s/node_modules/@playwright/test');
(async () => {
  const browser = await webkit.launch();
  const ctx = await browser.newContext({ viewport: { width: 1200, height: 800 } });
  await ctx.addCookies([{ name: 'mnfz_window', value: '%(token)s', url: 'http://127.0.0.1:49376' }]);
  const page = await ctx.newPage();
  const errors = [], missing = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('response', (r) => { if (r.status() >= 400) missing.push(r.status() + ' ' + new URL(r.url()).pathname); });
  await page.goto('http://127.0.0.1:49376/');
  await page.waitForFunction(() => !!window.MnfzShell && !!window.MnfzReader);
  const home = await page.locator('#homeComposer').isVisible();
  const hidden = await page.evaluate(() => getComputedStyle(document.getElementById('agentConnectOthersBtn')).display);
  await page.locator('#fileInput, input[type=file][accept*=pdf]').first().setInputFiles('%(pdf)s');
  await page.locator('.word-box').first().waitFor({ state: 'attached', timeout: 60000 });
  await page.evaluate(() => window.eval('addQuickStickyNote(); stickyNotes[0].text = "offline note"; saveStickyNotes();'));
  await page.waitForTimeout(2500);
  const saved = await page.locator('#saveState').textContent();
  await page.screenshot({ path: '%(root)s/reviews/MNFZ_REDESIGN_REVIEW/screenshots/after/1200x800_en_light_desktop_app.png' });
  console.log(JSON.stringify({ home, connect_entry: hidden, saved, errors, missing }));
  await browser.close();
})();
"""


def main() -> None:
    from macos.build import web_assets
    out = pathlib.Path(tempfile.mkdtemp(prefix="mnfz-desktop-"))
    res = out / "res"
    res.mkdir()
    web_assets(res, out)
    home = out / "home"
    env = {k: v for k, v in os.environ.items() if not k.startswith("MNFZ_")}
    env.update(HOME=str(home), PYTHONPATH=str(res))
    launcher = ("import sys, os; sys.path.insert(0, %r); os.chdir(%r); import server; "
                "server.ROOT = __import__('pathlib').Path(%r); server.main()") % (str(res), str(res), str(res))
    proc = subprocess.Popen([sys.executable, "-c", launcher], env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        proc.stdin.write(TOKEN + "\n")
        proc.stdin.flush()
        ready = proc.stdout.readline().strip()
        if not ready.startswith("READY"):
            raise SystemExit("server did not start: " + proc.stderr.read()[-1500:])
        time.sleep(1)
        sys.path.insert(0, str(ROOT))
        from tests.make_pdfs import build
        pdf = out / "book.pdf"
        pdf.write_bytes(build(3))
        script = out / "drive.js"
        script.write_text(BROWSER % {"root": ROOT, "token": TOKEN, "pdf": pdf})
        done = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=200)
        if done.returncode:
            raise SystemExit(done.stderr[-1500:])
        result = json.loads(done.stdout.strip().splitlines()[-1])
        result["staged_modules"] = sorted(p.name for p in res.glob("*.py"))
        (ROOT / "reviews/MNFZ_REDESIGN_REVIEW/evidence/desktop_smoke.json").write_text(json.dumps(result, indent=1))
        print(json.dumps(result))
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
