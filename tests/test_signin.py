"""Sign-in accepts a Google token only for the value this browser was given, once."""
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import app as server
import auth


class SignIn(unittest.TestCase):
    def google(self, client, nonce, sub="signin-1"):
        payload = {"sub": sub, "email": f"{sub}@example.test", "name": "Reader", "nonce": nonce}
        with mock.patch.object(auth, "verify_google_token", return_value=payload):
            return client.post("/auth/google", json={"credential": "synthetic"})

    def test_issued_value_is_required_and_used_once(self):
        client = TestClient(server.app)
        nonce = client.get("/auth/nonce").json()["nonce"]
        response = self.google(client, nonce)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        self.assertEqual(client.get("/auth/me").json()["user"]["email"], "signin-1@example.test")
        self.assertEqual(self.google(client, nonce).status_code, 401)          # replay

    def test_a_token_from_elsewhere_is_refused(self):
        client = TestClient(server.app)
        self.assertEqual(self.google(client, "anything").status_code, 401)     # never asked for a value
        client.get("/auth/nonce")
        self.assertEqual(self.google(client, "someone-elses").status_code, 401)
        self.assertEqual(client.get("/auth/me").status_code, 401)

    def test_bad_google_token_is_refused(self):
        client = TestClient(server.app)
        client.get("/auth/nonce")
        with mock.patch.object(auth, "verify_google_token", return_value=None):
            self.assertEqual(client.post("/auth/google", json={"credential": "x"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
