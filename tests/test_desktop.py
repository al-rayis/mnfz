import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from desktop_runtime.server import AUTHORITY, create_app


class Downloads(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, MNFZ_MAC_DOWNLOAD_URL="", MNFZ_PREVIEW_MAC="0",
                             MNFZ_WINDOWS_DOWNLOAD_URL="", MNFZ_PREVIEW_WINDOWS="0")
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app.app, follow_redirects=False)

    def test_cloud_library_and_unpublished_release(self):
        html = self.client.get("/").text
        self.assertIn('data-runtime="cloud"', html)
        self.assertIn('href="/desktop"', html)
        self.assertIn('data-release="pending"', self.client.get("/desktop").text)
        self.assertEqual(self.client.get("/desktop/download").headers["location"], "/desktop")

    def test_release_redirect(self):
        os.environ["MNFZ_MAC_DOWNLOAD_URL"] = "https://downloads.example.org/Mnfz.zip"
        self.assertIn('data-release="ready"', self.client.get("/desktop").text)
        result = self.client.get("/desktop/download")
        self.assertEqual(result.status_code, 302)
        self.assertEqual(result.headers["location"], os.environ["MNFZ_MAC_DOWNLOAD_URL"])

    def test_windows_can_publish_independently(self):
        path = "/desktop/download/windows"
        self.assertEqual(self.client.get(path).headers["location"], "/desktop")
        url = "https://downloads.example.org/Mnfz.exe"
        os.environ.update(MNFZ_WINDOWS_DOWNLOAD_URL=url, MNFZ_PREVIEW_WINDOWS="1")
        page = self.client.get("/desktop").text
        self.assertIn('data-windows="preview"', page)
        self.assertIn('data-release="pending"', page)
        self.assertEqual(self.client.head(path).headers["location"], url)
        self.assertEqual(self.client.get(path).headers["location"], url)
        self.assertEqual(self.client.get("/desktop/download").headers["location"], "/desktop")

    def test_reject_insecure_download(self):
        os.environ["MNFZ_MAC_DOWNLOAD_URL"] = "http://downloads.example.org/Mnfz.zip"
        self.assertIn('data-release="pending"', self.client.get("/desktop").text)
        self.assertEqual(self.client.get("/install.sh").status_code, 404)

    def test_mac_install_script(self):
        os.environ["MNFZ_MAC_DOWNLOAD_URL"] = "https://downloads.example.org/Mnfz.zip"
        res = self.client.get("/install.sh")
        self.assertEqual(res.status_code, 200)
        self.assertIn("https://downloads.example.org/Mnfz.zip", res.text)
        self.assertIn("shasum -a 256", res.text)
        self.assertIn("ditto -x -k", res.text)


class PrivateWindow(unittest.TestCase):
    def test_window_only_access(self):
        from fastapi import FastAPI
        from pathlib import Path
        from tempfile import TemporaryDirectory

        instance = FastAPI()
        instance.add_api_route("/", app.read_root, methods=["GET"])
        instance.add_api_route("/voices", app.list_voices, methods=["GET"])
        instance.add_api_route("/desktop", app.desktop_page, methods=["GET"])
        with TemporaryDirectory() as root, patch("desktop_runtime.server.ROOT", Path(root)), \
                patch.object(app, "app", instance), patch.object(app, "DESKTOP", True):
            (Path(root) / "pdfjs").mkdir()
            client = TestClient(create_app(b"test-session"), base_url="http://" + AUTHORITY)
            self.assertEqual(client.get("/").status_code, 403)
            client.cookies.set("mnfz_window", "test-session")
            self.assertEqual(client.get("/", headers={"origin": "https://example.org"}).status_code, 403)
            self.assertEqual(client.get("/", headers={"host": "example.org"}).status_code, 403)
            self.assertEqual(client.get("/desktop").status_code, 404)
            page = client.get("/")
            self.assertIn('data-runtime="desktop"', page.text)
            self.assertIn("default-src 'self'", page.headers["content-security-policy"])
            engines = {v["engine"] for v in client.get("/voices").json()["voices"]}
            self.assertNotIn("azure", engines)
            self.assertIn("voice_clone", engines)
