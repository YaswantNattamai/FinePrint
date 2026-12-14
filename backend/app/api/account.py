import uuid

from fastapi import APIRouter, Request, status
from pydantic import BaseModel
from sqlalchemy import delete, select

from app.api.deps import SessionDep
from app.auth.dependencies import CurrentUserDep
from app.database.chats import ensure_profile
from app.database.models import Document, Profile
from app.storage import delete_auth_user

router = APIRouter(tags=["account"])


class MeOut(BaseModel):
    id: uuid.UUID
    email: str


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUserDep, session: SessionDep) -> MeOut:
    await ensure_profile(session, user)
    await session.commit()
    return MeOut(id=user.id, email=user.email)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(request: Request, user: CurrentUserDep, session: SessionDep) -> None:
    """Delete everything: files, documents, chunks, chats, citations, and the login itself."""
    paths = list(
        await session.scalars(select(Document.storage_path).where(Document.user_id == user.id))
    )
    await request.app.state.storage.delete(paths)
    # profiles -> documents/chunks/threads/messages/citations all cascade.
    await session.execute(delete(Profile).where(Profile.id == user.id))
    await session.commit()
    await delete_auth_user(request.app.state.http, str(user.id))
