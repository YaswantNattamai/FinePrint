"""Upload validation and ownership at the HTTP boundary (no DB, no Storage, no network)."""

import uuid
from datetime import UTC, datetime

import httpx
import pytest

from app.api import documents as documents_api
from app.auth.dependencies import CurrentUser, get_current_user
from app.config import settings
from app.database.models import Document
from app.database.session import get_session
from app.main import app
from tests.conftest import OTHER_USER_ID, USER_ID
from tests.ingestion.pdf_fixtures import text_pdf

PDF = text_pdf(["RESIDENTIAL LEASE\nThis lease is made between the landlord and the tenant."])


class FakeSession:
    def __init__(self, documents: dict | None = None):
        self.documents = documents or {}
        self.added: list = []

    def add(self, obj):
        obj.created_at = datetime.now(UTC)
        self.added.append(obj)

    async def get(self, model, key):
        return self.documents.get(key)

    async def commit(self):
        pass

    async def refresh(self, obj):
        pass


class FakeStorage:
    def __init__(self):
        self.uploads: list[tuple[str, int, str]] = []

    async def upload(self, path, data, content_type):
        self.uploads.append((path, len(data), content_type))


class FakeProcessor:
    def __init__(self):
        self.processed: list[uuid.UUID] = []

    async def process(self, document_id):
        self.processed.append(document_id)


@pytest.fixture
def env(monkeypatch):
    session = FakeSession()
    app.state.storage = FakeStorage()
    app.state.processor = FakeProcessor()
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(USER_ID, "me@example.com")

    async def session_override():
        yield session

    app.dependency_overrides[get_session] = session_override

    async def no_profile(session, user):
        pass

    async def count(session, user):
        return 0

    monkeypatch.setattr(documents_api, "ensure_profile", no_profile)
    monkeypatch.setattr(documents_api.docs, "count_documents", count)
    yield session
    app.dependency_overrides.clear()


async def post_file(name: str, data: bytes, content_type: str = "application/pdf"):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/documents", files={"file": (name, data, content_type)})


async def test_upload_stores_file_creates_row_and_schedules_processing(env):
    response = await post_file("My Lease.pdf", PDF)

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "processing" and body["title"] == "My Lease"
    (path, size, mime) = app.state.storage.uploads[0]
    assert path == f"{USER_ID}/{body['id']}.pdf" and size == len(PDF) and mime == "application/pdf"
    assert app.state.processor.processed == [uuid.UUID(body["id"])]


async def test_file_type_comes_from_bytes_not_the_claimed_type(env):
    response = await post_file("contract.pdf", b"PK\x03\x04 a docx really", "application/pdf")
    assert response.status_code == 415
    assert app.state.storage.uploads == []


async def test_too_large(env, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    response = await post_file("big.pdf", b"%PDF-" + b"0" * (1024 * 1024 + 10))
    assert response.status_code == 413


async def test_too_many_pages(env, monkeypatch):
    monkeypatch.setattr(settings, "max_pages", 2)
    response = await post_file("long.pdf", text_pdf(["page one text"] * 3))
    assert response.status_code == 422 and "3 pages" in response.json()["detail"]


async def test_document_quota(env, monkeypatch):
    async def full(session, user):
        return settings.max_documents_per_user

    monkeypatch.setattr(documents_api.docs, "count_documents", full)
    response = await post_file("one-more.pdf", PDF)
    assert response.status_code == 409


async def test_cannot_read_someone_elses_document(env):
    theirs = Document(
        id=uuid.uuid4(), user_id=OTHER_USER_ID, title="Their lease", doc_type="lease",
        filename="x.pdf", mime_type="application/pdf", size_bytes=1, storage_path="o/x.pdf",
        status="ready", created_at=datetime.now(UTC),
    )  # fmt: skip
    env.documents[theirs.id] = theirs
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get(f"/documents/{theirs.id}")).status_code == 403
        assert (await client.get(f"/documents/{theirs.id}/file")).status_code == 403
        assert (await client.delete(f"/documents/{theirs.id}")).status_code == 403
        assert (await client.get(f"/documents/{uuid.uuid4()}")).status_code == 404
