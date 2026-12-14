"""The PydanticAI chat agent: the only place the chat path talks to the model.

The agent sees the user's documents only through two bounded tools, and both tools are
scoped to `ctx.deps.user_id`. Every passage a tool returns is registered under a short label;
the grounding validator later checks the answer's citations against that registry.
"""

from pathlib import Path

from openai import AsyncOpenAI
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from app.assistant.deps import DocumentAgentDeps
from app.config import settings
from app.retrieval.passages import SourcePassage

INSTRUCTIONS = (Path(__file__).parent / "instructions.md").read_text(encoding="utf-8")
MAX_SEARCHES_PER_TURN = 8


def format_passage(label: str, passage: SourcePassage) -> str:
    section = passage.section or "No heading"
    return (
        f"[{label}] {passage.document_title} | {section} | {passage.page_label}\n{passage.content}"
    )


def chat_model(openai_client: AsyncOpenAI) -> OpenAIChatModel:
    return OpenAIChatModel(
        settings.openai_chat_model, provider=OpenAIProvider(openai_client=openai_client)
    )


def build_agent(openai_client: AsyncOpenAI) -> Agent[DocumentAgentDeps, str]:
    agent = Agent(
        chat_model(openai_client),
        deps_type=DocumentAgentDeps,
        output_type=str,
        instructions=INSTRUCTIONS,
        model_settings={"temperature": 0.1},
        retries=2,
    )

    @agent.instructions
    def documents_overview(ctx: RunContext[DocumentAgentDeps]) -> str:
        return f"## The user's documents\n{ctx.deps.documents_overview()}"

    @agent.tool
    async def search_documents(
        ctx: RunContext[DocumentAgentDeps],
        query: str,
        documents: list[str] | None = None,
    ) -> str:
        """Hybrid (meaning + keyword) search over the user's uploaded documents.

        Args:
            query: What to look for, phrased like contract wording,
                e.g. "early termination fee" or "water damage exclusion".
            documents: Optional document labels to search within, e.g. ["D1"]. Omit to
                search all of the user's documents.
        """
        if len(ctx.deps.searches) >= MAX_SEARCHES_PER_TURN:
            return "Search budget for this question is used up. Answer with what you have."
        ctx.deps.searches.append(query)
        passages = await ctx.deps.retriever.search(
            query, user_id=ctx.deps.user_id, document_ids=ctx.deps.document_ids_for(documents)
        )
        if not passages:
            return "No passages matched. Try contract-style wording or search all documents."
        return "\n\n---\n\n".join(
            format_passage(ctx.deps.registry.register(p), p) for p in passages
        )

    @agent.tool
    async def read_surrounding_chunks(
        ctx: RunContext[DocumentAgentDeps], label: str, radius: int = 1
    ) -> str:
        """Read the passages immediately before and after a passage you already retrieved.

        Args:
            label: A label from an earlier tool result, e.g. "S3".
            radius: How many neighbouring chunks on each side (1-2).
        """
        chunk_id = ctx.deps.registry.chunk_id_for(label)
        if chunk_id is None:
            return f"Unknown label {label}. Use a label from a previous search result."
        passages = await ctx.deps.retriever.surrounding(
            chunk_id, user_id=ctx.deps.user_id, radius=max(1, min(radius, 2))
        )
        return "\n\n---\n\n".join(
            format_passage(ctx.deps.registry.register(p), p) for p in passages
        )

    return agent
