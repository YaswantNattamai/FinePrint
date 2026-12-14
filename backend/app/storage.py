"""Supabase Storage (private bucket) + Auth admin calls, over plain httpx.

Only the backend holds the service-role key, so only the backend can read or write files.
The browser gets short-lived signed URLs to view an original document.
"""

import httpx

from app.config import settings

SIGNED_URL_SECONDS = 120


class StorageError(Exception):
    pass


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    key = settings.supabase_service_role_key.get_secret_value()
    return {"apikey": key, "Authorization": f"Bearer {key}", **(extra or {})}


def _check(response: httpx.Response, action: str) -> None:
    if response.status_code >= 400:
        raise StorageError(f"Storage {action} failed: {response.status_code} {response.text[:200]}")


class SupabaseStorage:
    def __init__(self, client: httpx.AsyncClient, bucket: str = settings.storage_bucket) -> None:
        self._client = client
        self._base = f"{settings.supabase_url}/storage/v1"
        self._bucket = bucket

    async def upload(self, path: str, data: bytes, content_type: str) -> None:
        response = await self._client.post(
            f"{self._base}/object/{self._bucket}/{path}",
            content=data,
            headers=_headers({"Content-Type": content_type, "x-upsert": "true"}),
            timeout=60,
        )
        _check(response, "upload")

    async def download(self, path: str) -> bytes:
        response = await self._client.get(
            f"{self._base}/object/{self._bucket}/{path}", headers=_headers(), timeout=60
        )
        _check(response, "download")
        return response.content

    async def delete(self, paths: list[str]) -> None:
        if not paths:
            return
        response = await self._client.request(
            "DELETE",
            f"{self._base}/object/{self._bucket}",
            json={"prefixes": paths},
            headers=_headers(),
            timeout=30,
        )
        _check(response, "delete")

    async def signed_url(self, path: str) -> str:
        response = await self._client.post(
            f"{self._base}/object/sign/{self._bucket}/{path}",
            json={"expiresIn": SIGNED_URL_SECONDS},
            headers=_headers(),
            timeout=15,
        )
        _check(response, "sign")
        return f"{self._base}{response.json()['signedURL']}"


async def delete_auth_user(client: httpx.AsyncClient, user_id: str) -> None:
    response = await client.delete(
        f"{settings.supabase_url}/auth/v1/admin/users/{user_id}", headers=_headers(), timeout=15
    )
    if response.status_code not in (200, 204, 404):
        raise StorageError(f"Deleting the auth user failed: {response.status_code}")
