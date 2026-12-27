"""Sessions, consent binding, grants, expiry, revocation, replay and account isolation."""
import base64
import hashlib
import os
import re
import tempfile
import threading
import time
import unittest
import urllib.parse
from unittest import mock

import fitz
from fastapi.testclient import TestClient

import app as server
import auth
import identity
from tests import support

CALLBACK = "http://localhost:5173/callback"
VERIFIER = "verifier-0123456789-abcdefghijklmnopqrstuvwxyz-ABCDEF"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
RESOURCE = "https://mnfz.app/mcp"


def pdf(text="Alpha beta gamma delta epsilon.") -> bytes:
    doc = fitz.open()
    doc.new_page().insert_text((60, 90), text)
    return doc.tobytes()


def field(html, name):
    return re.search(rf'name="{name}" value="([^"]+)"', html).group(1)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = auth.DB_PATH
        auth.DB_PATH = os.path.join(self.tmp.name, "t.db")
        auth.init_db()
        self.client = TestClient(server.app)

    def tearDown(self):
        auth.DB_PATH = self.old
        self.tmp.cleanup()

    def oauth_page(self, client, **override):
        cid = client.post("/oauth/register", json={"client_name": "App", "redirect_uris": [CALLBACK]}).json()["client_id"]
        params = {"response_type": "code", "client_id": cid, "redirect_uri": CALLBACK, "code_challenge": CHALLENGE,
                  "code_challenge_method": "S256", "state": "s", "resource": RESOURCE, **override}
        return cid, client.get("/oauth/authorize", params=params)

    def allow(self, client, html, doc_id, decision="allow", scopes=("books:read",), **headers):
        return client.post("/approve", follow_redirects=False, headers=headers, data={
            "request": field(html, "request"), "csrf": field(html, "csrf"), "decision": decision,
            "doc": [doc_id], "scope": list(scopes)})

    def code_for(self, client, doc_id):
        cid, page = self.oauth_page(client)
        location = self.allow(client, page.text, doc_id).headers["location"]
        return cid, urllib.parse.parse_qs(urllib.parse.urlparse(location).query)["code"][0]

    def token(self, cid, code, **override):
        data = {"grant_type": "authorization_code", "code": code, "client_id": cid, "redirect_uri": CALLBACK,
                "code_verifier": VERIFIER, "resource": RESOURCE, **override}
        return TestClient(server.app).post("/oauth/token", data=data)


class Sessions(Base):
    def test_legacy_credential_upgrades_to_http_only_cookie_and_logout_ends_it(self):
        user = auth.get_or_create_user({"sub": "g1", "email": "a@example.test", "name": "A"})
        res = self.client.post("/auth/session/upgrade",
                               headers={"Authorization": f"Bearer {auth.create_app_token(user)}"})
        self.assertEqual(res.status_code, 200)
        cookie = res.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=lax", cookie)
        self.assertEqual(self.client.get("/auth/me").json()["user"]["email"], "a@example.test")
        raw = self.client.cookies.get(identity.SESSION_COOKIE)
        conn = auth.get_db()
        stored = [r[0] for r in conn.execute("SELECT digest FROM web_sessions")]
        conn.close()
        self.assertNotIn(raw, stored)
        self.assertEqual(self.client.post("/auth/logout").status_code, 200)
        stale = TestClient(server.app)
        stale.cookies.set(identity.SESSION_COOKIE, raw)
        self.assertEqual(stale.get("/user/docs").status_code, 401)
        # An ended session never silently becomes a guest workspace.
        self.assertEqual(stale.get("/api/spaces").status_code, 401)

    def test_cross_site_and_changed_account_writes_are_refused(self):
        a = support.sign_in(self.client, "a")
        evil = self.client.post("/api/spaces", json={"name": "x"}, headers={"Origin": "https://evil.example"})
        self.assertEqual((evil.status_code, evil.json()["error"]["code"]), (403, "CROSS_SITE"))
        moved = self.client.get("/user/docs", headers={"X-Mnfz-Account": str(a["id"] + 1)})
        self.assertEqual(moved.json()["error"]["code"], "ACCOUNT_CHANGED")
        good = self.client.post("/api/spaces", json={"name": "x"}, headers={"Origin": "http://testserver"})
        self.assertEqual(good.status_code, 200)

    def test_accounts_and_guest_stay_isolated(self):
        a, b, guest = TestClient(server.app), TestClient(server.app), TestClient(server.app)
        support.sign_in(a, "a")
        support.sign_in(b, "b")
        doc_id = support.upload(a, pdf())
        self.assertEqual([d["doc_id"] for d in a.get("/user/docs").json()["docs"]], [doc_id])
        self.assertEqual(b.get("/user/docs").json()["docs"], [])
        self.assertEqual(b.get(f"/user/docs/{doc_id}/file").status_code, 404)
        self.assertEqual(guest.get(f"/user/docs/{doc_id}/file").status_code, 401)


class FormerAddress(Base):
    """Connections made while the reader lived at mnfz.tech keep working; readers are sent to mnfz.app."""
    AT_OLD = {"X-Mnfz-Host": "mnfz.tech"}

    def test_metadata_names_the_address_it_was_asked_at_and_sign_in_happens_at_home(self):
        old = self.client.get("/.well-known/oauth-protected-resource", headers=self.AT_OLD).json()
        self.assertEqual((old["resource"], old["authorization_servers"]), ("https://mnfz.tech/mcp", ["https://mnfz.tech"]))
        server_old = self.client.get("/.well-known/oauth-authorization-server", headers=self.AT_OLD).json()
        self.assertEqual(server_old["issuer"], "https://mnfz.tech")
        self.assertEqual(server_old["token_endpoint"], "https://mnfz.tech/oauth/token")
        self.assertEqual(server_old["authorization_endpoint"], "https://mnfz.app/oauth/authorize")
        for headers in ({}, {"X-Mnfz-Host": "mnfz.app"}, {"X-Mnfz-Host": "evil.example"}):
            now = self.client.get("/.well-known/oauth-protected-resource", headers=headers).json()
            self.assertEqual(now["resource"], "https://mnfz.app/mcp")

    def test_a_connection_made_at_the_former_address_works_at_both_and_refreshes(self):
        user = support.sign_in(self.client, "a")
        doc_id = support.upload(self.client, pdf())
        grant_id = identity.create_grant(user["id"], scopes=["books:read"], docs=[doc_id],
                                         audience="https://mnfz.tech/mcp", label="Old")
        tokens = identity.issue_tokens(grant_id)
        for resource in ("https://mnfz.tech/mcp", "https://mnfz.app/mcp"):
            access = {"Authorization": f"Bearer {tokens['access_token']}"}
            for extra in ({}, self.AT_OLD):
                self.assertEqual(support.rpc(support.external(), {**access, **extra}, "tools/list").status_code, 200)
            self.assertEqual(support.external().get("/api/agent/tools", headers=access).status_code, 401)
            res = support.external().post("/oauth/token", data={
                "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "resource": resource})
            self.assertEqual(res.status_code, 200, res.text)
            tokens = res.json()
        wrong = support.external().post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "resource": "https://evil.example/mcp"})
        self.assertEqual(wrong.status_code, 400)

    def test_approval_for_the_former_resource_completes(self):
        support.sign_in(self.client)
        doc_id = support.upload(self.client, pdf())
        cid, page = self.oauth_page(self.client, resource="https://mnfz.tech/mcp")
        location = self.allow(self.client, page.text, doc_id).headers["location"]
        code = urllib.parse.parse_qs(urllib.parse.urlparse(location).query)["code"][0]
        res = self.token(cid, code, resource="https://mnfz.tech/mcp")
        self.assertEqual(res.status_code, 200, res.text)

    def test_writes_are_accepted_only_from_the_address_in_use(self):
        support.sign_in(self.client)
        for host, origin, expected in (("mnfz.tech", "https://mnfz.tech", 200), ("mnfz.app", "https://mnfz.app", 200),
                                       ("mnfz.app", "https://mnfz.tech", 403), ("evil.example", "https://evil.example", 403)):
            res = self.client.post("/api/spaces", json={"name": "x"}, headers={"X-Mnfz-Host": host, "Origin": origin})
            self.assertEqual(res.status_code, expected, (host, origin))

    def test_pairing_opens_at_home(self):
        start = support.external().post("/api/agent/pair/start", headers=self.AT_OLD,
                                        json={"agent_name": "A", "scopes": ["books:read"]}).json()
        self.assertTrue(start["verification_url"].startswith("https://mnfz.app/pair/"))
        self.assertTrue(start["poll_url"].startswith("https://mnfz.tech/"))


class Consent(Base):
    def test_approval_binds_to_the_signed_in_account_not_the_guest_cookie(self):
        guest_doc = support.upload(self.client, pdf("guest words here"))      # leaves a guest cookie
        user = support.sign_in(self.client, "a")
        doc_id = support.upload(self.client, pdf())
        cid, code = self.code_for(self.client, doc_id)
        self.assertEqual(self.token(cid, code).status_code, 200)
        conn = auth.get_db()
        owners = {r[0] for r in conn.execute("SELECT owner_key FROM agent_grants")}
        resources = conn.execute("SELECT resources_json FROM agent_grants").fetchone()[0]
        conn.close()
        self.assertEqual(owners, {f"u:{user['id']}"})
        self.assertNotIn(guest_doc, resources)

    def test_switching_account_before_allow_is_refused(self):
        support.sign_in(self.client, "a")
        doc_id = support.upload(self.client, pdf())
        _, page = self.oauth_page(self.client)
        support.sign_in(self.client, "b")
        res = self.allow(self.client, page.text, doc_id)
        self.assertEqual(res.status_code, 409)
        self.assertNotIn("location", res.headers)

    def test_deny_expiry_csrf_and_cross_origin(self):
        support.sign_in(self.client)
        doc_id = support.upload(self.client, pdf())
        _, page = self.oauth_page(self.client)
        self.assertEqual(self.allow(self.client, page.text, doc_id, Origin="https://evil.example").status_code, 403)
        forged = self.client.post("/approve", data={"request": field(page.text, "request"), "csrf": "no",
                                                    "decision": "allow", "doc": [doc_id], "scope": ["books:read"]})
        self.assertEqual(forged.status_code, 403)
        with mock.patch.object(identity.time, "time", return_value=time.time() + identity.PENDING_TTL + 5):
            self.assertIn(self.allow(self.client, page.text, doc_id).status_code, (401, 404))
        denied = self.allow(self.client, page.text, doc_id, decision="deny")
        self.assertIn("error=access_denied", denied.headers["location"])
        conn = auth.get_db()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM agent_grants").fetchone()[0], 0)
        conn.close()

    def test_real_browser_form_post_with_null_origin_is_accepted_only_same_origin(self):
        support.sign_in(self.client)
        doc_id = support.upload(self.client, pdf())
        _, page = self.oauth_page(self.client)
        for site in ("cross-site", "same-site"):
            refused = self.allow(self.client, page.text, doc_id, Origin="null", **{"Sec-Fetch-Site": site})
            self.assertEqual(refused.status_code, 403, site)
        ok = self.allow(self.client, page.text, doc_id, Origin="null", **{"Sec-Fetch-Site": "same-origin"})
        self.assertIn("code=", ok.headers["location"])

    def test_exact_redirect_resource_and_pkce(self):
        support.sign_in(self.client)
        doc_id = support.upload(self.client, pdf())
        for bad in ({"redirect_uri": CALLBACK + "/x"}, {"resource": "https://mnfz.app/api/agent"},
                    {"resource": ""}, {"code_challenge_method": "plain"}):
            self.assertEqual(self.oauth_page(self.client, **bad)[1].status_code, 400, bad)
        for bad in ({"code_verifier": "wrong" * 10}, {"redirect_uri": CALLBACK + "x"},
                    {"resource": "https://mnfz.app/api/agent"}, {"client_id": "other"}):
            cid, code = self.code_for(self.client, doc_id)
            self.assertEqual(self.token(cid, code, **bad).status_code, 400, bad)
            self.assertEqual(self.token(cid, code).status_code, 400, "a failed attempt burns the code")

    def test_parallel_redemption_issues_one_token_and_codes_expire(self):
        support.sign_in(self.client)
        doc_id = support.upload(self.client, pdf())
        cid, code = self.code_for(self.client, doc_id)
        results = []

        def redeem():
            try:
                results.append(identity.exchange_code(code, cid, CALLBACK, VERIFIER, RESOURCE))
            except ValueError:
                results.append(None)
        threads = [threading.Thread(target=redeem) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sum(r is not None for r in results), 1)
        cid, code = self.code_for(self.client, doc_id)
        with mock.patch.object(identity.time, "time", return_value=time.time() + identity.CODE_TTL + 1):
            with self.assertRaises(ValueError):
                identity.exchange_code(code, cid, CALLBACK, VERIFIER, RESOURCE)


class Grants(Base):
    def setUp(self):
        super().setUp()
        self.user = support.sign_in(self.client)
        self.doc = support.upload(self.client, pdf())
        self.other = support.upload(self.client, pdf("another private book"), "other.pdf")

    def test_only_selected_books_and_scopes_on_every_adapter(self):
        _, mcp = support.grant(self.user, docs=[self.doc], scopes=support.READ)
        _, http = support.grant(self.user, docs=[self.doc], scopes=support.READ, audience="/api/agent")
        out = support.external()
        for doc_id in (self.other, "0" * 64):     # private and unknown look identical
            args = {"doc_id": doc_id}
            self.assertEqual(support.tool(out, mcp, "mnfz_get_chapters", args)["error"]["code"], "BOOK_UNAVAILABLE")
            self.assertEqual(out.post("/api/agent/tools/mnfz_get_chapters", headers=http, json=args).status_code, 404)
            self.assertEqual(out.get(f"/api/docs/{doc_id}/chapters", headers=http).status_code, 404)
        note = support.note(self.doc, 1, "beta gamma", "A suggestion")
        self.assertEqual(support.tool(out, mcp, "mnfz_pin_note", note)["error"]["code"], "SCOPE_REQUIRED")
        self.assertEqual(out.post("/api/agent/tools/mnfz_pin_note", headers=http, json=note).status_code, 403)
        for method, path in (("get", "/user/docs"), ("get", f"/user/docs/{self.doc}/file"), ("get", "/api/kg/brief"),
                             ("post", "/api/notes"), ("delete", "/api/spaces/x"), ("get", "/api/whatsapp/status")):
            res = out.request(method.upper(), path, headers=http)
            self.assertEqual(res.status_code, 403, path)
        self.assertEqual(out.get("/api/spaces", headers=mcp).status_code, 401, "MCP token is not a REST token")
        listed = support.rpc(out, mcp, "tools/list").json()["result"]["tools"]
        self.assertNotIn("mnfz_pin_note", {t["name"] for t in listed})

    def test_removed_book_revocation_expiry_and_disconnect(self):
        grant_id, mcp = support.grant(self.user, docs=[self.doc], scopes=support.READ)
        out = support.external()
        self.client.delete(f"/user/docs/{self.doc}")
        auth_conn = auth.get_db()
        auth_conn.execute("DELETE FROM doc_pages WHERE doc_id=?", (self.doc,))
        auth_conn.commit()
        auth_conn.close()
        self.assertEqual(support.tool(out, mcp, "mnfz_get_chapters", {"doc_id": self.doc})["error"]["code"],
                         "BOOK_UNAVAILABLE")
        with mock.patch.object(identity.time, "time", return_value=time.time() + identity.ACCESS_TTL + 1):
            self.assertEqual(support.rpc(out, mcp, "ping").status_code, 401)
        self.assertTrue(identity.revoke_grant(f"u:{self.user['id']}", grant_id))
        self.assertEqual(support.rpc(out, mcp, "ping").status_code, 401)

    def test_pause_stops_everything_at_once_and_resume_restores_it(self):
        grant_id, mcp = support.grant(self.user, docs=[self.doc])
        _, http = support.grant(self.user, docs=[self.doc], audience="/api/agent")
        out, url = support.external(), f"/user/connections/{grant_id}"
        self.assertFalse(next(c for c in self.client.get("/user/connections").json()["connections"] if c["id"] == grant_id)["paused"])
        stranger = TestClient(server.app)
        support.sign_in(stranger, "stranger")
        self.assertEqual(stranger.patch(url, json={"paused": True}).status_code, 404)
        self.assertEqual(stranger.get(url + "/activity").json()["activity"], [])
        self.assertEqual(out.patch(url, json={"paused": True}, headers=mcp).status_code, 401)   # never by the assistant
        self.assertEqual(support.rpc(out, mcp, "ping").status_code, 200)
        self.assertTrue(self.client.patch(url, json={"paused": True}).json()["paused"])
        paused = support.rpc(out, mcp, "ping")
        self.assertEqual((paused.status_code, paused.json()["error"]["code"]), (503, "PAUSED"))
        self.assertNotIn("www-authenticate", paused.headers)                                    # no reconnect loop
        self.assertEqual(out.get("/api/agent/tools", headers=http).status_code, 200)            # the other one goes on
        self.client.patch(url, json={"paused": False})
        self.assertEqual(support.rpc(out, mcp, "ping").status_code, 200)

    def test_activity_lists_marks_and_ideas_with_the_readers_decision(self):
        grant_id, mcp = support.grant(self.user, docs=[self.doc])
        _, other = support.grant(self.user, docs=[self.doc])
        out = support.external()
        saved = support.tool(out, mcp, "mnfz_pin_note", support.note(self.doc, 1, "beta gamma", "A suggestion"))
        self.assertTrue(saved["ok"], saved)
        self.client.post(f"/user/notes/{saved['id']}/review", json={"action": "verify"})
        rows = self.client.get(f"/user/connections/{grant_id}/activity").json()["activity"]
        self.assertEqual([(r["kind"], r["page"], r["text"], r["review"]) for r in rows], [("mark", 1, "beta gamma", "verified")])

    def test_refresh_rotates_and_replay_revokes_the_family(self):
        grant_id, _ = support.grant(self.user, docs=[self.doc])
        first = identity.issue_tokens(grant_id)
        out = TestClient(server.app)
        body = {"grant_type": "refresh_token", "refresh_token": first["refresh_token"], "resource": RESOURCE}
        second = out.post("/oauth/token", data=body)
        self.assertEqual(second.status_code, 200)
        self.assertNotEqual(second.json()["refresh_token"], first["refresh_token"])
        self.assertEqual(out.post("/oauth/token", data=body).status_code, 400)
        headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
        self.assertEqual(support.rpc(out, headers, "ping").status_code, 401)

    def test_pairing_rate_limit_denial_and_retired_secrets(self):
        out = TestClient(server.app)
        started = [out.post("/api/agent/pair/start", json={"agent_name": "x"}) for _ in range(6)]
        self.assertEqual([r.status_code for r in started], [200] * 5 + [429])
        self.assertIn("retry-after", started[-1].headers)
        page = self.client.get(f"/pair/{started[0].json()['user_code']}")
        self.allow(self.client, page.text, self.doc, decision="deny")
        res = out.post("/api/agent/pair/poll", json={"device_code": started[0].json()["device_code"]})
        self.assertEqual(res.json()["status"], "access_denied")
        self.assertEqual(out.post("/api/agent/tokens", json={}).status_code, 410)
        self.assertEqual(out.get("/mcp/anything").status_code, 410)

    def test_arabic_approval_page(self):
        cid = self.client.post("/oauth/register", json={"redirect_uris": [CALLBACK]}).json()["client_id"]
        page = self.client.get("/oauth/authorize", headers={"Accept-Language": "ar"}, params={
            "response_type": "code", "client_id": cid, "redirect_uri": CALLBACK, "code_challenge": CHALLENGE,
            "code_challenge_method": "S256", "resource": RESOURCE})
        self.assertIn('dir="rtl"', page.text)
        for label in ("قراءة الكتب المحددة", "اقتراح ملاحظات وتظليل", "سماح", "رفض"):
            self.assertIn(label, page.text)


if __name__ == "__main__":
    unittest.main()
