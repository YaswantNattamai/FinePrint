"""FastAPI entrypoint. Long-lived clients live on app.state, created once in the lifespan."""

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import account, chat, documents, threads
from app.assistant.agent import build_agent
from app.config import settings
from app.database.documents import processing_document_ids
from app.database.session import create_engine, create_session_factory
from app.ingestion.ocr import VisionTranscriber
from app.ingestion.pipeline import DocumentProcessor
from app.ingestion.summary import build_summary_agent
from app.llm.embeddings import Embedder, create_openai_client
from app.log_config import configure_logging
from app.retrieval.queries import PassageStore
from app.retrieval.retriever import DocumentRetriever
from app.storage import SupabaseStorage

log = structlog.get_logger()


async def resume_unfinished(app: FastAPI) -> None:
    """Documents left in `processing` by a restart or deploy are picked up again."""
    async with app.state.session_factory() as session:
        ids = await processing_document_ids(session)
    if ids:
        log.info("resuming_document_processing", count=len(ids))
    for document_id in ids:
        task = asyncio.create_task(app.state.processor.process(document_id))
        app.state.background_tasks.add(task)
        task.add_done_callback(app.state.background_tasks.discard)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    engine = create_engine()
    openai_client = create_openai_client()
    session_factory = create_session_factory(engine)
    embedder = Embedder(openai_client)

    app.state.session_factory = session_factory
    app.state.http = httpx.AsyncClient()
    app.state.storage = SupabaseStorage(app.state.http)
    app.state.agent = build_agent(openai_client)
    app.state.retriever = DocumentRetriever(
        PassageStore(session_factory),
        embedder.embed_one,
        candidates=settings.retrieval_candidates,
        top_k=settings.retrieval_top_k,
        rrf_k=settings.rrf_k,
    )
    app.state.processor = DocumentProcessor(
        session_factory=session_factory,
        storage=app.state.storage,
        embedder=embedder,
        transcribe=VisionTranscriber(openai_client),
        summary_agent=build_summary_agent(openai_client),
        semaphore=asyncio.Semaphore(settings.max_concurrent_processing),
    )
    app.state.background_tasks = set()
    await resume_unfinished(app)
    yield
    for task in app.state.background_tasks:
        task.cancel()
    await app.state.http.aclose()
    await openai_client.close()
    await engine.dispose()


app = FastAPI(title="Fine Print API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(chat.router)
app.include_router(threads.router)
app.include_router(documents.router)
app.include_router(account.router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    # psycopg's async driver can't run on Windows' default Proactor event loop.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=8000)
    asyncio.run(uvicorn.Server(config).serve(), loop_factory=loop_factory)
