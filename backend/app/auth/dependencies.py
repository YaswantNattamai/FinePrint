"""Supabase JWT verification at the FastAPI boundary.

We verify by asking Supabase Auth who the token belongs to (`GET /auth/v1/user`).
That is one network hop per request, but it can't get signature/expiry/revocation
logic wrong. Local JWKS verification can replace `verify_token` later without
touching any route.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    email: str


async def verify_token(client: httpx.AsyncClient, token: str) -> CurrentUser:
    try:
        response = await client.get(
            f"{settings.supabase_url}/auth/v1/user",
            headers={
                "apikey": settings.supabase_anon_key.get_secret_value(),
                "Authorization": f"Bearer {token}",
            },
            timeout=10,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Auth service unavailable") from exc

    if response.status_code in (401, 403):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    if response.status_code != 200:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Auth service error")

    body = response.json()
    user = CurrentUser(id=uuid.UUID(body["id"]), email=(body.get("email") or "").lower())
    if settings.email_domains and user.email.rpartition("@")[2] not in settings.email_domains:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This email domain is not allowed")
    return user


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    return await verify_token(request.app.state.http, credentials.credentials)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
