import uuid

import pytest
from pydantic_ai.messages import ModelRequest, ModelResponse

from app.chat.messages import (
    ChatStreamRequest,
    latest_user_question,
    strip_citation_markers,
    to_model_history,
)
from app.chat.streaming import data_part, sse, text_delta
from app.database.models import ChatMessage


def request(*messages: dict) -> ChatStreamRequest:
    return ChatStreamRequest.model_validate(
        {"id": str(uuid.uuid4()), "messages": list(messages), "trigger": "submit-message"}
    )


def test_latest_user_question_reads_text_parts():
    body = request(
        {"id": "1", "role": "user", "parts": [{"type": "text", "text": "Old question"}]},
        {"id": "2", "role": "assistant", "parts": [{"type": "text", "text": "Old answer"}]},
        {"id": "3", "role": "user", "parts": [{"type": "text", "text": "  What is AWS?  "}]},
    )
    assert latest_user_question(body) == "What is AWS?"


def test_last_message_must_be_user():
    body = request({"id": "1", "role": "assistant", "parts": [{"type": "text", "text": "hi"}]})
    with pytest.raises(ValueError):
        latest_user_question(body)


def test_empty_question_rejected():
    body = request({"id": "1", "role": "user", "parts": [{"type": "text", "text": "  "}]})
    with pytest.raises(ValueError):
        latest_user_question(body)


def test_strip_citation_markers():
    assert strip_citation_markers("Up 5% [S1]. Down [S2, S3].") == "Up 5%. Down."
    assert strip_citation_markers("Pets allowed [ S1, S2 ].") == "Pets allowed."


def test_history_conversion_and_marker_stripping():
    history = to_model_history(
        [
            ChatMessage(role="user", content="Q1", parts=[]),
            ChatMessage(role="assistant", content="A1 [S1]", parts=[]),
        ]
    )
    assert isinstance(history[0], ModelRequest)
    assert isinstance(history[1], ModelResponse)
    assert history[1].parts[0].content == "A1"


def test_sse_encoding():
    assert sse("[DONE]") == "data: [DONE]\n\n"
    assert text_delta("a", "hi") == 'data: {"type":"text-delta","id":"a","delta":"hi"}\n\n'
    assert '"transient":true' in data_part("status", {}, transient=True)
