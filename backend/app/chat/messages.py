"""Conversion between the AI SDK wire format and what the agent / database need."""

import re
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)

from app.database.models import ChatMessage

MAX_QUESTION_CHARS = 4000
_CITATION_MARKER = re.compile(r"\s?\[\s*S\d+(?:\s*[,;]\s*S\d+)*\s*\]")


class UIMessagePart(BaseModel):
    model_config = ConfigDict(extra="allow")
    type: str
    text: str | None = None


class UIMessage(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    role: Literal["system", "user", "assistant"]
    parts: list[UIMessagePart] = Field(default_factory=list)


class ChatStreamRequest(BaseModel):
    """Body sent by the AI SDK `DefaultChatTransport`: `{ id, messages, trigger, ... }`."""

    model_config = ConfigDict(extra="allow")
    id: uuid.UUID = Field(description="chat thread id (useChat `id`)")
    messages: list[UIMessage] = Field(min_length=1)


def text_of(message: UIMessage) -> str:
    return "".join(p.text or "" for p in message.parts if p.type == "text").strip()


def latest_user_question(request: ChatStreamRequest) -> str:
    """Only the newest user message is taken from the client.

    History comes from the database, so a client can't forge earlier assistant turns.
    """
    last = request.messages[-1]
    if last.role != "user":
        raise ValueError("The last message must come from the user.")
    question = text_of(last)
    if not question:
        raise ValueError("The question is empty.")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"The question is longer than {MAX_QUESTION_CHARS} characters.")
    return question


def strip_citation_markers(text: str) -> str:
    """Old answers' [S#] labels belong to old turns; drop them so they can't be reused."""
    return _CITATION_MARKER.sub("", text)


def to_model_history(messages: list[ChatMessage]) -> list[ModelMessage]:
    history: list[ModelMessage] = []
    for message in messages:
        if message.role == "user":
            history.append(ModelRequest(parts=[UserPromptPart(content=message.content)]))
        else:
            text = strip_citation_markers(message.content)
            history.append(ModelResponse(parts=[TextPart(content=text)]))
    return history


class StoredUIMessage(BaseModel):
    """A persisted message, shaped like an AI SDK UIMessage for `useChat({ messages })`."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    id: str
    role: str
    parts: list[dict[str, Any]]


def to_ui_message(message: ChatMessage) -> StoredUIMessage:
    return StoredUIMessage(id=str(message.id), role=message.role, parts=message.parts)
