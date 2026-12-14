"""Document + chunk persistence. Every read/write is scoped to the owning user."""

import uuid
from collections.abc import Sequence

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.deps import UserDocument
from app.auth.dependencies import CurrentUser
from app.database.models import Document, DocumentChunk


async def list_documents(session: AsyncSession, user: CurrentUser) -> list[Document]:
    stmt = select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
    return list((await session.scalars(stmt)).all())


async def count_documents(session: AsyncSession, user: CurrentUser) -> int:
    stmt = select(func.count()).select_from(Document).where(Document.user_id == user.id)
    return (await session.execute(stmt)).scalar_one()


async def get_owned_document(
    session: AsyncSession, user: CurrentUser, document_id: uuid.UUID
) -> Document:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    if document.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your document")
    return document


async def ready_documents_for_agent(session: AsyncSession, user: CurrentUser) -> list[UserDocument]:
    """The user's ready documents, oldest first, labelled D1, D2, ... for the agent."""
    stmt = (
        select(Document)
        .where(Document.user_id == user.id, Document.status == "ready")
        .order_by(Document.created_at)
    )
    return [
        UserDocument(
            label=f"D{n}", id=d.id, title=d.title, doc_type=d.doc_type, page_count=d.page_count
        )
        for n, d in enumerate((await session.scalars(stmt)).all(), start=1)
    ]


async def processing_document_ids(session: AsyncSession) -> list[uuid.UUID]:
    stmt = select(Document.id).where(Document.status == "processing")
    return list((await session.scalars(stmt)).all())


async def replace_chunks(
    session: AsyncSession, document_id: uuid.UUID, chunks: Sequence[dict]
) -> None:
    """Idempotent reprocessing: drop the document's old chunks, insert the new set."""
    await session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    for start in range(0, len(chunks), 200):
        await session.execute(insert(DocumentChunk), list(chunks[start : start + 200]))
