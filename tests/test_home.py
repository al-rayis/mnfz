"""Home markup, routes, bilingual label sets and the no-JavaScript-guess fallbacks."""
import pathlib
import re
import unittest

from fastapi.testclient import TestClient

import app as server

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
SHELL = (ROOT / "static/ui/shell.js").read_text(encoding="utf-8")
CONNECT = (ROOT / "static/ui/connect.js").read_text(encoding="utf-8")
READER = (ROOT / "static/ui/reader.js").read_text(encoding="utf-8")
SYNC = (ROOT / "static/ui/sync.js").read_text(encoding="utf-8")


def keys(source: str, lang: str) -> set[str]:
    block = source[source.index("const STR = {"):]
    block = block[:block.index("\n};")]
    english, arabic = block.index("\n    en: {"), block.index("\n    ar: {")
    part = block[english:arabic] if lang == "en" else block[arabic:]
    part = part[part.index("{") + 1:]
    return set(re.findall(r"(?:^\s+|, )([A-Za-z_]+):\s*(?=['\"])", part, re.M))


class Home(unittest.TestCase):
    def test_static_assets_are_served_and_names_are_restricted(self):
        client = TestClient(server.app)
        for name in ("shell.js", "shell.css", "connect.js", "reader.js", "reader.css", "sync.js", "mnjm.js", "touch.js", "reading.js", "reading.css", "i18n.js"):
            self.assertEqual(client.get(f"/ui/{name}").status_code, 200, name)
            self.assertIn(f"/ui/{name}", client.get("/").text)
            etag = client.get(f"/ui/{name}").headers["etag"]
            self.assertEqual(client.get(f"/ui/{name}", headers={"If-None-Match": etag}).status_code, 304, name)
        for bad in ("../app.py", "%2e%2e%2fapp.py", "shell.py", "missing.js"):
            self.assertEqual(client.get(f"/ui/{bad}").status_code, 404, bad)

    def test_one_composer_one_upload_and_no_starter_cards(self):
        home = HTML[HTML.index('id="agentStandaloneView"'):HTML.index('id="agentRecentCol"')]
        self.assertEqual(home.count("<textarea"), 1)
        self.assertEqual(home.count('id="agentUploadPdfBtn"'), 1)
        for gone in ("agent-starter-card", "agentUploadInlineBtn", "agentContextSelect", "railUploadBtn"):
            self.assertNotIn(f'id="{gone}"', HTML)
        self.assertNotIn('class="agent-starter-card"', HTML)

    def test_every_menu_destination_is_present_once(self):
        menu = HTML[HTML.index('id="spLeftRail"'):HTML.index('id="shellScrim"')]
        found = re.findall(r'data-t="([a-z]+)"', menu)
        for key in ("home", "library", "mnjm", "studio", "voices", "connect", "whatsapp", "desktop", "stats",
                    "settings", "help"):
            self.assertEqual(found.count(key), 1, key)

    def test_english_and_arabic_label_sets_match(self):
        for source in (SHELL, CONNECT, READER, SYNC):
            english, arabic = keys(source, "en"), keys(source, "ar")
            self.assertGreater(len(english), 5)
            self.assertEqual(english ^ arabic, set())

    def test_no_developer_terms_or_inline_copy_handlers(self):
        for source in (SHELL, CONNECT, READER):
            strings = source[source.index("const STR = {"):source.index("\n};", source.index("const STR = {"))]
            self.assertIsNone(re.search(r"Hermes|MCP|Ontology|Knowledge Graph|JSON|curl|\bCLI\b", strings))
        self.assertNotIn("onclick=\"copyTextFeedback(", HTML)

    def test_sample_fallback_and_explicit_book_choice(self):
        self.assertIn("loadSamplePdf(code)", SHELL)
        self.assertIn("never guess a book from recency", SHELL)
        self.assertNotIn("setTimeout(handleStartupDeepLink", HTML)
        self.assertNotIn("localStorage.setItem('mnfz_token'", HTML)


if __name__ == "__main__":
    unittest.main()
