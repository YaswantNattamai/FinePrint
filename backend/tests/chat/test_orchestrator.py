"""End-to-end turn tests with a scripted model: tool call -> streamed answer -> grounding.

The LLM is faked with PydanticAI's FunctionModel, but the real agent tools, passage registry,
grounding validator and stream encoder run, so the citation contract is what's under test.
"""

import json
import uuid
from contextlib import asynccontextmanager

import pytest
from openai import AsyncOpenAI
from pydantic_ai.messages import ModelRequest, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from app.assistant.agent import build_agent
from app.assistant.deps import DocumentAgentDeps, UserDocument
from app.auth.dependencies import CurrentUser
from app.chat import orchestrator
from app.chat.orchestrator import TurnContext, stream_turn
from app.retrieval.retriever import DocumentRetriever
from tests.conftest import USER_ID, make_passage
from tests.retrieval.test_retriever import FakeStore, fake_embed


def scripted_model(answer_chunks: list[str]) -> FunctionModel:
    async def stream(messages, info: AgentInfo):
        searched = any(
            isinstance(m, ModelRequest) and any(isinstance(p, ToolReturnPart) for p in m.parts)
            for m in messages
        )
        if not searched:
            yield {
                0: DeltaToolCall(
                    name="search_documents",
                    json_args='{"query": "security deposit return", "documents": ["D1"]}',
                    tool_call_id="call-1",
                )
            }
        else:
            for chunk in answer_chunks:
                yield chunk

    return FunctionModel(stream_function=stream)


@pytest.fixture
def saved(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    async def fake_save_turn(session, **kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(orchestrator, "save_turn", fake_save_turn)
    return calls


@asynccontextmanager
async def no_db_session():
    yield None


def make_turn() -> TurnContext:
    user = CurrentUser(id=USER_ID, email="renter@example.com")
    thread_id = uuid.uuid4()
    store = FakeStore(semantic=[make_passage(1), make_passage(2)], lexical=[make_passage(2)])
    return TurnContext(
        user=user,
        thread_id=thread_id,
        question="When do I get my deposit back?",
        history=[],
        deps=DocumentAgentDeps(
            user_id=user.id,
            thread_id=thread_id,
            retriever=DocumentRetriever(store, fake_embed),
            documents=[
                UserDocument(
                    label="D1",
                    id=uuid.UUID(int=1000),
                    title="Apartment lease – 12 Oak Street",
                    doc_type="lease",
                    page_count=9,
                )
            ],
        ),
    )


async def run(answer_chunks: list[str]) -> list[dict | str]:
    agent = build_agent(AsyncOpenAI(api_key="sk-test"))
    events: list[dict | str] = []
    with agent.override(model=scripted_model(answer_chunks)):
        async for frame in stream_turn(agent, make_turn(), no_db_session):
            assert frame.startswith("data: ") and frame.endswith("\n\n")
            payload = frame[6:-2]
            events.append(payload if payload == "[DONE]" else json.loads(payload))
    return events


def types(events) -> list[str]:
    return [e if isinstance(e, str) else e["type"] for e in events]


async def test_grounded_answer_streams_text_then_citations_and_persists(saved):
    events = await run(["Your deposit is returned ", "within 21 days [S1]."])

    kinds = types(events)
    assert kinds[0] == "start" and kinds[-1] == "[DONE]"
    assert "data-status" in kinds  # tool progress was surfaced
    text = "".join(e["delta"] for e in events if isinstance(e, dict) and e["type"] == "text-delta")
    assert text == "Your deposit is returned within 21 days [S1]."
    (citations,) = [
        e["data"] for e in events if isinstance(e, dict) and e["type"] == "data-citations"
    ]
    assert [c["label"] for c in citations] == ["S1"]
    assert citations[0]["documentTitle"] == "Apartment lease – 12 Oak Street"
    assert citations[0]["pageNumber"] == 4  # S1 = passage 2: in both legs, so RRF ranks it first
    assert kinds.index("data-citations") < kinds.index("finish")
    assert "error" not in kinds

    (turn,) = saved
    assert turn["assistant_text"] == text
    assert turn["citations"][0].label == "S1"
    assert turn["usage"]["searches"] == ["security deposit return"]


async def test_citation_to_unretrieved_passage_is_a_controlled_failure(saved):
    events = await run(["Your landlord owes you $5,000 [S42]."])

    kinds = types(events)
    assert "error" in kinds and "finish" not in kinds and "data-citations" not in kinds
    error = next(e for e in events if isinstance(e, dict) and e["type"] == "error")
    assert "S42" in error["errorText"]
    assert saved == []  # nothing unverified is persisted


async def test_uncited_answer_is_rejected(saved):
    events = await run(["Landlords usually return deposits quickly."])
    assert "error" in types(events)
    assert saved == []


async def test_explicit_insufficient_evidence_is_accepted(saved):
    events = await run(["I couldn't find this in your documents."])
    kinds = types(events)
    assert "finish" in kinds and "error" not in kinds
    (citations,) = [
        e["data"] for e in events if isinstance(e, dict) and e["type"] == "data-citations"
    ]
    assert citations == []
    assert len(saved) == 1


async def test_document_label_filter_reaches_the_retriever(saved):
    """The model asked for ["D1"]; the tool must translate it to that document's id."""
    calls: list = []
    turn = make_turn()
    original = turn.deps.retriever.search

    async def spy(query, **kwargs):
        calls.append(kwargs)
        return await original(query, **kwargs)

    turn.deps.retriever.search = spy  # type: ignore[method-assign]
    agent = build_agent(AsyncOpenAI(api_key="sk-test"))
    with agent.override(model=scripted_model(["Within 21 days [S1]."])):
        async for _ in stream_turn(agent, turn, no_db_session):
            pass
    assert calls == [{"user_id": USER_ID, "document_ids": [uuid.UUID(int=1000)]}]
