"""Plain-language "key terms" summary, written once per document at upload time.

The whole document (up to a size cap) is shown to the model as labelled passages. The output
must pass the same grounding validator as chat answers; if it doesn't, PydanticAI's output
validator sends the error back to the model to fix (ModelRetry) before giving up.
"""

from typing import Literal

from openai import AsyncOpenAI
from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelRetry, RunContext

from app.assistant.agent import chat_model, format_passage
from app.assistant.outputs import GroundedAnswer
from app.grounding.registry import PassageRegistry
from app.grounding.validator import GroundingError, validate_answer
from app.retrieval.passages import SourcePassage

MAX_SUMMARY_CHARS = 240_000  # ~60k tokens; longer documents are summarised from the start

DocType = Literal[
    "lease", "insurance", "employment", "subscription", "loan", "warranty",
    "terms_of_service", "medical", "other",
]  # fmt: skip

INSTRUCTIONS = """\
You read one document a person uploaded (a lease, insurance policy, contract, terms of service,
bill, warranty…) and write the "key terms" they should know, in plain English.

Return:
- title: a short, specific name, e.g. "Apartment lease – 12 Oak Street" or
  "Phone insurance policy – Acme Mobile". Max 60 characters.
- doc_type: the closest category.
- key_terms: Markdown using exactly these headings, in this order, each with 1–5 bullets:
  ### What this is
  ### Money
  ### Dates and deadlines
  ### Ending or cancelling
  ### What's covered and what isn't
  ### Your obligations
  ### Watch out for
  Every bullet ends with citation labels exactly as given, e.g. [S4] or [S4, S9].
  Copy amounts, dates and notice periods exactly. Explain jargon in plain words.
  If a heading doesn't apply or isn't in the document, write one bullet:
  "Not stated in this document." (no citation).
  "Watch out for" lists terms that work against the reader: penalties, auto-renewal,
  short deadlines, waived rights, arbitration, one-sided changes. Calm, factual, no advice.
"""


class KeyTermsDraft(BaseModel):
    title: str = Field(max_length=80)
    doc_type: DocType
    key_terms: str


def build_summary_agent(openai_client: AsyncOpenAI) -> Agent[PassageRegistry, KeyTermsDraft]:
    agent = Agent(
        chat_model(openai_client),
        deps_type=PassageRegistry,
        output_type=KeyTermsDraft,
        instructions=INSTRUCTIONS,
        model_settings={"temperature": 0.1},
        retries=2,
    )

    @agent.output_validator
    def grounded(ctx: RunContext[PassageRegistry], draft: KeyTermsDraft) -> KeyTermsDraft:
        try:
            validate_answer(draft.key_terms, ctx.deps)
        except GroundingError as exc:
            raise ModelRetry(
                f"{exc} Only use labels that appear in the document passages."
            ) from exc
        return draft

    return agent


def summary_prompt(passages: list[SourcePassage], registry: PassageRegistry) -> str:
    parts: list[str] = []
    total = 0
    for passage in passages:
        block = format_passage(registry.register(passage), passage)
        if total + len(block) > MAX_SUMMARY_CHARS:
            parts.append("[Document truncated: the rest was too long to include.]")
            break
        parts.append(block)
        total += len(block)
    return "Document passages, in reading order:\n\n" + "\n\n---\n\n".join(parts)


async def summarize(
    agent: Agent[PassageRegistry, KeyTermsDraft], passages: list[SourcePassage]
) -> tuple[KeyTermsDraft, GroundedAnswer]:
    registry = PassageRegistry()
    result = await agent.run(summary_prompt(passages, registry), deps=registry)
    draft = result.output
    return draft, validate_answer(draft.key_terms, registry)
