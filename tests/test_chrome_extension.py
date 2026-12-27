import io
import json
import unittest
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

import app as mnfz_app


class ChromeExtensionTests(unittest.TestCase):
    def setUp(self):
        self.ext_dir = Path(__file__).resolve().parent.parent / "chrome-extension"
        self.client = TestClient(mnfz_app.app)

    def test_manifest_v3_structure_and_assets_exist(self):
        manifest_path = self.ext_dir / "manifest.json"
        self.assertTrue(manifest_path.is_file())
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(m["manifest_version"], 3)
        self.assertIn("https://mnfz.app/*", m["host_permissions"])
        self.assertIn("https://mnfz.tech/*", m["host_permissions"])
        self.assertTrue((self.ext_dir / m["background"]["service_worker"]).is_file())
        self.assertTrue((self.ext_dir / m["action"]["default_popup"]).is_file())
        for icon_rel in m["icons"].values():
            p = self.ext_dir / icon_rel
            self.assertTrue(p.is_file(), f"Missing icon {icon_rel}")
            self.assertEqual(p.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        for cs in m["content_scripts"]:
            for rel in cs.get("js", []) + cs.get("css", []):
                self.assertTrue((self.ext_dir / rel).is_file(), f"Missing content script asset {rel}")

    def test_download_chrome_extension_zip_endpoint(self):
        res = self.client.get("/chrome-extension.zip")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("content-type"), "application/zip")
        with zipfile.ZipFile(io.BytesIO(res.content), "r") as zf:
            names = set(zf.namelist())
        self.assertIn("mnfz-chrome-extension/manifest.json", names)
        self.assertIn("mnfz-chrome-extension/background.js", names)
        self.assertIn("mnfz-chrome-extension/content.js", names)
        self.assertIn("mnfz-chrome-extension/popup.html", names)
        self.assertIn("mnfz-chrome-extension/icons/icon128.png", names)


if __name__ == "__main__":
    unittest.main()
