import uuid

import httpx
import pytest
from fastapi import HTTPException

from app.auth.dependencies import verify_token
from app.config import settings

USER_ID = str(uuid.uuid4())


def client_returning(status: int, body: dict | None = None) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/auth/v1/user"
        assert request.headers["Authorization"] == "Bearer token-123"
        assert request.headers["apikey"]  # Supabase requires the anon key too
        return httpx.Response(status, json=body or {})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_valid_token_returns_user():
    client = client_returning(200, {"id": USER_ID, "email": "Analyst@Driftwood.example"})
    user = await verify_token(client, "token-123")
    assert str(user.id) == USER_ID
    assert user.email == "analyst@driftwood.example"


@pytest.mark.parametrize("status", [401, 403])
async def test_rejected_token_is_401(status):
    with pytest.raises(HTTPException) as exc:
        await verify_token(client_returning(status), "token-123")
    assert exc.value.status_code == 401


async def test_supabase_outage_is_502():
    with pytest.raises(HTTPException) as exc:
        await verify_token(client_returning(500), "token-123")
    assert exc.value.status_code == 502


async def test_email_domain_allowlist(monkeypatch):
    monkeypatch.setitem(settings.__dict__, "email_domains", {"driftwood.example"})
    ok = client_returning(200, {"id": USER_ID, "email": "a@driftwood.example"})
    assert (await verify_token(ok, "token-123")).email == "a@driftwood.example"

    outsider = client_returning(200, {"id": USER_ID, "email": "a@gmail.example"})
    with pytest.raises(HTTPException) as exc:
        await verify_token(outsider, "token-123")
    assert exc.value.status_code == 403
