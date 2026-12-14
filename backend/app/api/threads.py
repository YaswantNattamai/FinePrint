import uuid
from datetime import datetime

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.api.deps import SessionDep
from app.auth.dependencies import CurrentUserDep
from app.chat.messages import StoredUIMessage, to_ui_message
from app.database import chats

router = APIRouter(prefix="/threads", tags=["threads"])


class ThreadOut(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class RenameThread(BaseModel):
    title: str = Field(min_length=1, max_length=200)


@router.get("", response_model=list[ThreadOut], response_model_by_alias=True)
async def list_threads(user: CurrentUserDep, session: SessionDep):
    return await chats.list_threads(session, user)


@router.get(
    "/{thread_id}/messages", response_model=list[StoredUIMessage], response_model_by_alias=True
)
async def thread_messages(thread_id: uuid.UUID, user: CurrentUserDep, session: SessionDep):
    await chats.get_owned_thread(session, user, thread_id)
    return [to_ui_message(m) for m in await chats.list_messages(session, thread_id)]


@router.patch("/{thread_id}", response_model=ThreadOut, response_model_by_alias=True)
async def rename_thread(
    thread_id: uuid.UUID, body: RenameThread, user: CurrentUserDep, session: SessionDep
):
    return await chats.rename_thread(session, user, thread_id, body.title)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread(thread_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> None:
    await chats.delete_thread(session, user, thread_id)
