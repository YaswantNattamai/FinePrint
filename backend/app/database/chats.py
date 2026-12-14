"""Chat thread / message / citation persistence. Every query is scoped to the verified user."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.outputs import Citation
from app.auth.dependencies import CurrentUser
from app.database.models import ChatMessage, ChatThread, MessageCitation, Profile

TITLE_MAX_CHARS = 60


async def ensure_profile(session: AsyncSession, user: CurrentUser) -> None:
    stmt = (
        insert(Profile)
        .values(id=user.id, email=user.email)
        .on_conflict_do_update(index_elements=[Profile.id], set_={"email": user.email})
    )
    await session.execute(stmt)


async def list_threads(session: AsyncSession, user: CurrentUser) -> list[ChatThread]:
    stmt = (
        select(ChatThread)
        .where(ChatThread.user_id == user.id)
        .order_by(ChatThread.updated_at.desc())
        .limit(100)
    )
    return list((await session.scalars(stmt)).all())


async def get_owned_thread(
    session: AsyncSession, user: CurrentUser, thread_id: uuid.UUID
) -> ChatThread:
    thread = await session.get(ChatThread, thread_id)
    if thread is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thread not found")
    if thread.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your thread")
    return thread


async def get_or_create_thread(
    session: AsyncSession, user: CurrentUser, thread_id: uuid.UUID
) -> ChatThread:
    """The SPA generates the thread id client-side; the first message creates the row."""
    thread = await session.get(ChatThread, thread_id)
    if thread is None:
        await ensure_profile(session, user)
        thread = ChatThread(id=thread_id, user_id=user.id)
        session.add(thread)
        await session.flush()
        return thread
    if thread.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your thread")
    return thread


async def rename_thread(
    session: AsyncSession, user: CurrentUser, thread_id: uuid.UUID, title: str
) -> ChatThread:
    thread = await get_owned_thread(session, user, thread_id)
    thread.title = title.strip()[:TITLE_MAX_CHARS] or thread.title
    await session.commit()
    return thread


async def delete_thread(session: AsyncSession, user: CurrentUser, thread_id: uuid.UUID) -> None:
    await get_owned_thread(session, user, thread_id)
    await session.execute(delete(ChatThread).where(ChatThread.id == thread_id))
    await session.commit()


async def list_messages(
    session: AsyncSession, thread_id: uuid.UUID, limit: int | None = None
) -> list[ChatMessage]:
    """Oldest first. With `limit`, the most recent `limit` messages."""
    stmt = select(ChatMessage).where(ChatMessage.thread_id == thread_id)
    if limit is None:
        stmt = stmt.order_by(ChatMessage.created_at, ChatMessage.role.desc())
        return list((await session.scalars(stmt)).all())
    stmt = stmt.order_by(ChatMessage.created_at.desc(), ChatMessage.role).limit(limit)
    return list(reversed((await session.scalars(stmt)).all()))


def title_from_question(question: str) -> str:
    title = " ".join(question.split())
    return title if len(title) <= TITLE_MAX_CHARS else title[: TITLE_MAX_CHARS - 1] + "…"


async def save_turn(
    session: AsyncSession,
    *,
    user: CurrentUser,
    thread_id: uuid.UUID,
    user_text: str,
    assistant_message_id: uuid.UUID,
    assistant_text: str,
    assistant_parts: list[dict],
    citations: list[Citation],
    usage: dict | None,
) -> None:
    """Persist a completed turn atomically: thread (if new), both messages, citations."""
    thread = await get_or_create_thread(session, user, thread_id)
    now = datetime.now(UTC)
    session.add(
        ChatMessage(
            thread_id=thread.id,
            role="user",
            content=user_text,
            parts=[{"type": "text", "text": user_text}],
            created_at=now,
        )
    )
    session.add(
        ChatMessage(
            id=assistant_message_id,
            thread_id=thread.id,
            role="assistant",
            content=assistant_text,
            parts=assistant_parts,
            usage=usage,
            # Same timestamp as the user message; ordering ties break on role.
            created_at=now,
        )
    )
    await session.flush()
    for citation in citations:
        session.add(
            MessageCitation(
                message_id=assistant_message_id,
                chunk_id=citation.chunk_id,
                label=citation.label,
                excerpt=citation.excerpt,
                source=citation.model_dump(mode="json", by_alias=True, exclude={"excerpt"}),
            )
        )
    values: dict = {"updated_at": func.now()}
    if thread.title == "New chat":
        values["title"] = title_from_question(user_text)
    await session.execute(update(ChatThread).where(ChatThread.id == thread.id).values(**values))
    await session.commit()


async def count_recent_questions(session: AsyncSession, user: CurrentUser, hours: int = 1) -> int:
    """Questions asked in the last `hours`. Stored in Postgres, so it holds across instances."""
    stmt = (
        select(func.count())
        .select_from(ChatMessage)
        .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
        .where(
            ChatThread.user_id == user.id,
            ChatMessage.role == "user",
            ChatMessage.created_at > func.now() - timedelta(hours=hours),
        )
    )
    return (await session.execute(stmt)).scalar_one()
