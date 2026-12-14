"""DocumentProcessor end to end with fakes at the I/O boundaries (Storage, DB, embeddings).

The summary agent is real, driven by a scripted model, so the grounding contract for summaries
(citations must be real passages; ModelRetry on violation) is exercised.
"""

import asyncio
import uuid
from contextlib import asynccontextmanager

import pytest
from openai import AsyncOpenAI
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.database.models import Document
from app.ingestion import pipeline
from app.ingestion.pipeline import GENERIC_FAILURE, DocumentProcessor, default_title
from app.ingestion.summary import build_summary_agent
from tests.conftest import USER_ID
from tests.ingestion.pdf_fixtures import scanned_pdf, text_pdf

PAGES = [
    "RESIDENTIAL LEASE\nThis lease is made between Oak Properties LLC and the tenant named below.",
    "7. Security Deposit\nThe tenant pays a deposit of $1,800. It is returned within 21 days.",
]


class FakeStorage:
    def __init__(self, data: bytes | Exception):
        self.data = data

    async def download(self, path: str) -> bytes:
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class FakeEmbedder:
    async def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


class FakeSession:
    def __init__(self, db: dict):
        self.db = db

    async def get(self, model, key):
        return self.db.get(key)

    async def commit(self):
        pass

    async def rollback(self):
        pass


async def no_ocr(image: bytes) -> str:
    return ""


def summary_model(*key_terms_attempts: str) -> tuple[FunctionModel, list[int]]:
    calls = [0]

    def respond(messages, info: AgentInfo) -> ModelResponse:
        text = key_terms_attempts[min(calls[0], len(key_terms_attempts) - 1)]
        calls[0] += 1
        args = {"title": "Apartment lease – 12 Oak Street", "doc_type": "lease", "key_terms": text}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])

    return FunctionModel(respond), calls


VALID_SUMMARY = "### Money\n- Deposit of $1,800 [S2].\n### Pets\n- Not stated in this document."


@pytest.fixture
def written(monkeypatch) -> list[list[dict]]:
    batches: list[list[dict]] = []

    async def fake_replace_chunks(session, document_id, rows):
        batches.append(list(rows))

    monkeypatch.setattr(pipeline, "replace_chunks", fake_replace_chunks)
    return batches


def make_document(filename="Lease_2025.pdf", title=None) -> Document:
    return Document(
        id=uuid.uuid4(),
        user_id=USER_ID,
        title=title or default_title(filename),
        doc_type="other",
        filename=filename,
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path=f"{USER_ID}/x.pdf",
        status="processing",
    )


async def run(document: Document, data, *summaries: str) -> tuple[Document, list[int]]:
    db = {document.id: document}

    @asynccontextmanager
    async def sessions():
        yield FakeSession(db)

    agent = build_summary_agent(AsyncOpenAI(api_key="sk-test"))
    model, calls = summary_model(*(summaries or (VALID_SUMMARY,)))
    processor = DocumentProcessor(
        session_factory=sessions,
        storage=FakeStorage(data),
        embedder=FakeEmbedder(),
        transcribe=no_ocr,
        summary_agent=agent,
        semaphore=asyncio.Semaphore(1),
    )
    with agent.override(model=model):
        await processor.process(document.id)
    return db[document.id], calls


async def test_text_pdf_becomes_ready_with_chunks_and_grounded_summary(written):
    document, _ = await run(make_document(), text_pdf(PAGES))

    assert document.status == "ready" and document.error is None
    assert document.page_count == 2
    assert document.title == "Apartment lease – 12 Oak Street"  # default title replaced
    assert document.doc_type == "lease"

    (rows,) = written
    assert all(r["user_id"] == USER_ID and r["document_id"] == document.id for r in rows)
    assert all(r["content"].startswith("Apartment lease – 12 Oak Street") for r in rows)
    assert any("$1,800" in r["content"] for r in rows)

    citations = document.summary["citations"]
    assert [c["label"] for c in citations] == ["S2"]
    assert citations[0]["chunkId"] in {str(r["id"]) for r in rows}  # cites a real stored chunk
    assert citations[0]["documentTitle"] == "Apartment lease – 12 Oak Street"


async def test_user_supplied_title_is_kept(written):
    document, _ = await run(make_document(title="My flat"), text_pdf(PAGES))
    assert document.title == "My flat"


async def test_summary_with_bad_citation_is_retried(written):
    bad = "### Money\n- Deposit of $9,999 [S99]."
    document, calls = await run(make_document(), text_pdf(PAGES), bad, VALID_SUMMARY)
    assert calls[0] == 2
    assert document.summary["text"] == VALID_SUMMARY


async def test_persistently_ungrounded_summary_is_dropped_but_document_is_searchable(written):
    bad = "### Money\n- Deposit of $9,999 [S99]."
    document, _ = await run(make_document(), text_pdf(PAGES), bad)
    assert document.status == "ready"
    assert document.summary is None
    assert len(written) == 1


async def test_unreadable_scan_fails_with_actionable_message(written):
    document, _ = await run(make_document(), scanned_pdf())
    assert document.status == "failed"
    assert "No readable text" in document.error
    assert written == []


async def test_unexpected_errors_fail_with_generic_message(written):
    document, _ = await run(make_document(), RuntimeError("storage exploded"))
    assert document.status == "failed"
    assert document.error == GENERIC_FAILURE


def test_default_title():
    assert default_title("my_lease-2025.pdf") == "my lease 2025"
    assert default_title(".pdf") == "Untitled document"
