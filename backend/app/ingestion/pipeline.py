"""Process one uploaded document: download -> extract -> structure -> chunk -> summarise ->
embed -> write. Runs in the background after the upload request returns.

The final write is one transaction (chunks + summary + status=ready), so a document is either
fully searchable or not at all. Failures mark the document `failed` with a message the user
can act on; the original file stays in Storage so it can be retried.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePath

import structlog
from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.documents import replace_chunks
from app.database.models import Document
from app.ingestion.chunking import Chunk, chunk_blocks
from app.ingestion.extract import ExtractionError, TranscribeFn, extract_pages
from app.ingestion.filetypes import sniff
from app.ingestion.structure import pages_to_blocks
from app.ingestion.summary import KeyTermsDraft, summarize
from app.llm.embeddings import Embedder
from app.retrieval.passages import SourcePassage
from app.storage import SupabaseStorage

log = structlog.get_logger()

GENERIC_FAILURE = "Something went wrong while reading this document. Please try again."


def default_title(filename: str) -> str:
    name = PurePath(filename).name
    stem = (name.rsplit(".", 1)[0] if "." in name else name).replace("_", " ").replace("-", " ")
    return " ".join(stem.split())[:80] or "Untitled document"


def chunk_header(title: str, section: str | None) -> str:
    """Prepended to every chunk so its embedding and keywords know which document it's from."""
    return f"{title} — {section}" if section else title


def as_passages(
    document: Document, chunks: list[Chunk], ids: list[uuid.UUID]
) -> list[SourcePassage]:
    return [
        SourcePassage(
            chunk_id=chunk_id,
            document_id=document.id,
            chunk_index=chunk.index,
            document_title=document.title,
            doc_type=document.doc_type,
            section=chunk.section,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            content=chunk.text,
        )
        for chunk, chunk_id in zip(chunks, ids, strict=True)
    ]


@dataclass
class DocumentProcessor:
    session_factory: async_sessionmaker[AsyncSession]
    storage: SupabaseStorage
    embedder: Embedder
    transcribe: TranscribeFn
    summary_agent: Agent[object, KeyTermsDraft]
    semaphore: asyncio.Semaphore

    async def process(self, document_id: uuid.UUID) -> None:
        async with self.semaphore:  # bound concurrent OCR / embedding work per instance
            async with self.session_factory() as session:
                document = await session.get(Document, document_id)
            if document is None or document.status != "processing":
                return
            try:
                await self._process(document)
            except ExtractionError as exc:
                await self._fail(document_id, str(exc))
            except Exception:  # noqa: BLE001 — background job: record failure, don't vanish
                log.exception("document_processing_failed", document_id=str(document_id))
                await self._fail(document_id, GENERIC_FAILURE)

    async def _process(self, document: Document) -> None:
        started = datetime.now(UTC)
        data = await self.storage.download(document.storage_path)
        kind = sniff(data, document.filename)
        if kind is None:
            raise ExtractionError("Unsupported file type.")

        pages = await extract_pages(data, kind, self.transcribe)
        chunks = chunk_blocks(pages_to_blocks(pages))
        if not chunks:
            raise ExtractionError("No readable text found. Try a clearer scan or photo.")
        chunk_ids = [uuid.uuid4() for _ in chunks]

        # Summary first: it may improve the title, which goes into every chunk header.
        title, doc_type, summary = document.title, document.doc_type, None
        try:
            draft, grounded = await summarize(
                self.summary_agent, as_passages(document, chunks, chunk_ids)
            )
            if document.title == default_title(document.filename):
                title = draft.title
            doc_type = draft.doc_type
            summary = {
                "text": grounded.answer,
                "citations": [c.model_dump(mode="json", by_alias=True) for c in grounded.citations],
            }
        except Exception:  # noqa: BLE001 — a missing summary must not block search
            log.exception("summary_failed", document_id=str(document.id))

        texts = [f"{chunk_header(title, c.section)}\n\n{c.text}" for c in chunks]
        embeddings = await self.embedder.embed(texts)
        rows = [
            {
                "id": chunk_id,
                "document_id": document.id,
                "user_id": document.user_id,
                "chunk_index": chunk.index,
                "section": chunk.section,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "content": text,
                "token_count": chunk.token_count,
                "metadata_": {"ocr_pages": [p.page for p in pages if p.from_ocr]},
                "embedding": embedding,
            }
            for chunk, chunk_id, text, embedding in zip(
                chunks, chunk_ids, texts, embeddings, strict=True
            )
        ]

        async with self.session_factory() as session:
            await replace_chunks(session, document.id, rows)
            fresh = await session.get(Document, document.id)
            if fresh is None:  # deleted by the user while we were working
                await session.rollback()
                return
            fresh.title = title
            fresh.doc_type = doc_type
            fresh.summary = self._relabel_summary(summary, title, doc_type)
            fresh.page_count = max(p.page for p in pages)
            fresh.status = "ready"
            fresh.error = None
            fresh.processed_at = datetime.now(UTC)
            await session.commit()
        log.info(
            "document_processed",
            document_id=str(document.id),
            chunks=len(chunks),
            pages=len(pages),
            ocr_pages=sum(p.from_ocr for p in pages),
            seconds=round((datetime.now(UTC) - started).total_seconds(), 1),
        )

    @staticmethod
    def _relabel_summary(summary: dict | None, title: str, doc_type: str) -> dict | None:
        """Citations were built before the title was final; keep them consistent."""
        if summary is None:
            return None
        for citation in summary["citations"]:
            citation["documentTitle"] = title
            citation["docType"] = doc_type
        return summary

    async def _fail(self, document_id: uuid.UUID, message: str) -> None:
        async with self.session_factory() as session:
            document = await session.get(Document, document_id)
            if document is not None:
                document.status = "failed"
                document.error = message
                await session.commit()
