"""Synthetic accounts and scoped test credentials. Never touches real data."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

import app as mnfz_app
import auth
import identity

READ = ["books:read"]
SUGGEST = ["books:read", "notes:read", "annotations:suggest", "mnjm:read", "mnjm:suggest"]
PUBLIC = "https://mnfz.tech"


def sign_in(client: TestClient, name: str = "reader") -> dict:
    """Give this client a real web-session cookie for a synthetic user."""
    user = auth.get_or_create_user({"sub": f"test-{name}", "email": f"{name}@example.test", "name": name.title()})
    raw, _ = identity.create_session(user["id"])
    client.cookies.set(identity.SESSION_COOKIE, raw)
    return user


def upload(client: TestClient, data: bytes, name: str = "book.pdf") -> str:
    res = client.post("/extract", files={"file": (name, data, "application/pdf")})
    assert res.status_code == 200, res.text
    return res.json()["doc_id"]


def grant(user: dict, *, docs=(), spaces=(), scopes=SUGGEST, audience="/mcp", label="Test assistant"):
    """Returns (grant_id, headers) for a scoped, expiring credential."""
    grant_id = identity.create_grant(user["id"], scopes=scopes, docs=docs, spaces=spaces,
                                     audience=PUBLIC + audience, label=label)
    token = identity.issue_tokens(grant_id)["access_token"]
    return grant_id, {"Authorization": f"Bearer {token}"}


def external() -> TestClient:
    """An assistant: no cookies, its own connection."""
    return TestClient(mnfz_app.app)


def rpc(client: TestClient, headers: dict, method: str, params: dict | None = None):
    return client.post("/mcp", headers=headers,
                       json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def tool(client: TestClient, headers: dict, name: str, arguments: dict | None = None) -> dict:
    res = rpc(client, headers, "tools/call", {"name": name, "arguments": arguments or {}})
    assert res.status_code == 200, res.text
    return res.json()["result"]["structuredContent"]


def request_id() -> str:
    return str(uuid.uuid4())


def passage(doc_id: str, page: int, quote: str, **extra) -> dict:
    return {"doc_id": doc_id, "page": page, "quote": quote, **extra}


def note(doc_id: str, page: int, quote: str, text: str, **extra) -> dict:
    return {"request_id": request_id(), "purpose": "question", "reason": "Checks understanding",
            "passage": passage(doc_id, page, quote), "text": text, **extra}
