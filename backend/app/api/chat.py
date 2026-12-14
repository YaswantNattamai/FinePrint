from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from app.api.deps import SessionDep
from app.assistant.deps import DocumentAgentDeps
from app.auth.dependencies import CurrentUserDep
from app.chat.messages import ChatStreamRequest, latest_user_question, to_model_history
from app.chat.orchestrator import TurnContext, stream_turn
from app.chat.streaming import STREAM_HEADERS
from app.config import settings
from app.database.chats import count_recent_questions, list_messages
from app.database.documents import ready_documents_for_agent
from app.database.models import ChatThread

router = APIRouter(tags=["chat"])

HISTORY_MESSAGES = 10


@router.post("/chat/stream")
async def chat_stream(
    body: ChatStreamRequest, request: Request, user: CurrentUserDep, session: SessionDep
) -> StreamingResponse:
    # Everything that can fail with a proper HTTP status happens before streaming starts.
    try:
        question = latest_user_question(body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    if await count_recent_questions(session, user) >= settings.chat_messages_per_hour:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "You've reached the hourly question limit. Please try again a bit later.",
        )

    thread = await session.get(ChatThread, body.id)
    if thread is not None and thread.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your thread")
    history = (
        to_model_history(await list_messages(session, body.id, limit=HISTORY_MESSAGES))
        if thread is not None
        else []
    )

    turn = TurnContext(
        user=user,
        thread_id=body.id,
        question=question,
        history=history,
        deps=DocumentAgentDeps(
            user_id=user.id,
            thread_id=body.id,
            retriever=request.app.state.retriever,
            documents=await ready_documents_for_agent(session, user),
        ),
    )
    return StreamingResponse(
        stream_turn(request.app.state.agent, turn, request.app.state.session_factory),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )
