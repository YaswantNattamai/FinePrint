import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.api.deps import SessionDep
from app.auth.dependencies import CurrentUserDep
from app.config import settings
from app.database import documents as docs
from app.database.chats import ensure_profile
from app.database.models import Document
from app.ingestion.extract import ExtractionError, pdf_page_count
from app.ingestion.filetypes import EXTENSIONS, MIME_TYPES, sniff
from app.ingestion.pipeline import default_title

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)
    id: uuid.UUID
    title: str
    doc_type: str
    filename: str
    mime_type: str
    size_bytes: int
    status: str
    error: str | None
    page_count: int | None
    created_at: datetime
    processed_at: datetime | None


class DocumentDetail(DocumentOut):
    summary: dict[str, Any] | None


class FileUrl(BaseModel):
    url: str


def schedule_processing(request: Request, background: BackgroundTasks, doc_id: uuid.UUID) -> None:
    background.add_task(request.app.state.processor.process, doc_id)


@router.get("", response_model=list[DocumentOut], response_model_by_alias=True)
async def list_documents(user: CurrentUserDep, session: SessionDep):
    return await docs.list_documents(session, user)


@router.post(
    "",
    response_model=DocumentOut,
    response_model_by_alias=True,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    request: Request,
    background: BackgroundTasks,
    user: CurrentUserDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form(max_length=80)] = None,
):
    if await docs.count_documents(session, user) >= settings.max_documents_per_user:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"You can keep up to {settings.max_documents_per_user} documents. Delete one first.",
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Files can be up to {settings.max_upload_mb} MB."
        )
    filename = (file.filename or "document").strip()[:200]
    kind = sniff(data, filename)
    if kind is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Upload a PDF, a photo (JPG, PNG, WebP) or a .txt file.",
        )
    if kind == "pdf":
        try:
            pages = pdf_page_count(data)
        except ExtractionError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        if pages > settings.max_pages:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"This PDF has {pages} pages; the limit is {settings.max_pages}.",
            )

    await ensure_profile(session, user)
    doc_id = uuid.uuid4()
    storage_path = f"{user.id}/{doc_id}{EXTENSIONS[kind]}"
    await request.app.state.storage.upload(storage_path, data, MIME_TYPES[kind])
    document = Document(
        id=doc_id,
        user_id=user.id,
        title=(title or "").strip() or default_title(filename),
        doc_type="other",  # refined by the summary step
        filename=filename,
        mime_type=MIME_TYPES[kind],
        size_bytes=len(data),
        storage_path=storage_path,
        status="processing",
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
    schedule_processing(request, background, doc_id)
    return document


@router.get("/{document_id}", response_model=DocumentDetail, response_model_by_alias=True)
async def get_document(document_id: uuid.UUID, user: CurrentUserDep, session: SessionDep):
    return await docs.get_owned_document(session, user, document_id)


@router.get("/{document_id}/file", response_model=FileUrl)
async def document_file(
    document_id: uuid.UUID, request: Request, user: CurrentUserDep, session: SessionDep
) -> FileUrl:
    """A short-lived signed URL to view the original upload."""
    document = await docs.get_owned_document(session, user, document_id)
    return FileUrl(url=await request.app.state.storage.signed_url(document.storage_path))


@router.post(
    "/{document_id}/retry",
    response_model=DocumentOut,
    response_model_by_alias=True,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_document(
    document_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    user: CurrentUserDep,
    session: SessionDep,
):
    document = await docs.get_owned_document(session, user, document_id)
    if document.status != "failed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed documents can be retried.")
    document.status, document.error = "processing", None
    await session.commit()
    await session.refresh(document)
    schedule_processing(request, background, document_id)
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID, request: Request, user: CurrentUserDep, session: SessionDep
) -> None:
    document = await docs.get_owned_document(session, user, document_id)
    await request.app.state.storage.delete([document.storage_path])
    await session.delete(document)  # chunks cascade; old citations keep their snapshots
    await session.commit()
