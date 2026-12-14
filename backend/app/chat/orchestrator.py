"""One chat turn, end to end: agent run -> stream -> grounding check -> persist -> finish."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import structlog
from openai import OpenAIError
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    ModelMessage,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
)
from pydantic_ai.run import AgentRunResultEvent
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.assistant.deps import DocumentAgentDeps
from app.auth.dependencies import CurrentUser
from app.chat import streaming
from app.database.chats import save_turn
from app.grounding.validator import GroundingError, validate_answer

log = structlog.get_logger()

TEXT_PART_ID = "answer"


@dataclass
class TurnContext:
    user: CurrentUser
    thread_id: uuid.UUID
    question: str
    history: list[ModelMessage]
    deps: DocumentAgentDeps


def _tool_status(event: FunctionToolCallEvent) -> dict:
    args = event.part.args_as_dict()
    if event.part.tool_name == "search_documents":
        return {"kind": "search", "query": args.get("query", "")}
    return {"kind": "read", "label": args.get("label", "")}


async def stream_turn(
    agent: Agent[DocumentAgentDeps, str],
    turn: TurnContext,
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[str]:
    message_id = uuid.uuid4()
    yield streaming.start(str(message_id))
    yield streaming.start_step()

    text_open = False
    result = None
    try:
        # The context manager cancels the model run if the client disconnects mid-stream.
        async with agent.run_stream_events(
            turn.question, deps=turn.deps, message_history=turn.history
        ) as events:
            async for event in events:
                delta = ""
                if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                    delta = event.part.content
                elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                    delta = event.delta.content_delta
                elif isinstance(event, FunctionToolCallEvent):
                    yield streaming.data_part("status", _tool_status(event), transient=True)
                elif isinstance(event, AgentRunResultEvent):
                    result = event.result
                if delta:
                    if not text_open:
                        yield streaming.text_start(TEXT_PART_ID)
                        text_open = True
                    yield streaming.text_delta(TEXT_PART_ID, delta)
    except (AgentRunError, OpenAIError) as exc:
        log.error("agent_run_failed", thread_id=str(turn.thread_id), error=str(exc))
        yield streaming.error("The language model request failed. Please try again.")
        yield streaming.done()
        return

    if text_open:
        yield streaming.text_end(TEXT_PART_ID)

    answer = result.output if result is not None else ""
    try:
        grounded = validate_answer(answer, turn.deps.registry)
    except GroundingError as exc:
        # Controlled failure: nothing is persisted, and the UI marks the answer unverified.
        log.warning("grounding_failed", thread_id=str(turn.thread_id), reason=str(exc))
        yield streaming.error(f"Answer failed the citation check: {exc} Please rephrase or retry.")
        yield streaming.done()
        return

    citations = [c.model_dump(mode="json", by_alias=True) for c in grounded.citations]
    yield streaming.data_part("citations", citations)

    usage = result.usage if result is not None else None
    async with session_factory() as session:
        await save_turn(
            session,
            user=turn.user,
            thread_id=turn.thread_id,
            user_text=turn.question,
            assistant_message_id=message_id,
            assistant_text=grounded.answer,
            assistant_parts=[
                {"type": "text", "text": grounded.answer},
                {"type": "data-citations", "data": citations},
            ],
            citations=grounded.citations,
            usage={
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "requests": usage.requests,
                "searches": turn.deps.searches,
            }
            if usage
            else None,
        )
    log.info(
        "turn_completed",
        thread_id=str(turn.thread_id),
        citations=len(grounded.citations),
        searches=len(turn.deps.searches),
        insufficient_evidence=grounded.insufficient_evidence,
    )

    yield streaming.finish_step()
    yield streaming.finish()
    yield streaming.done()
