"""Grounding enforcement: the trust contract, in code rather than only in the prompt.

Invariants:
1. Every citation label maps to a passage retrieved during this turn.
2. An answer with no citations must explicitly say the documents don't cover it.
3. Violations raise GroundingError; the caller returns a controlled failure.
"""

import re

from app.assistant.outputs import Citation, GroundedAnswer
from app.grounding.registry import PassageRegistry

# The exact sentence the assistant must use when the documents don't answer the question.
INSUFFICIENT_EVIDENCE_PHRASE = "i couldn't find this in your documents"

# Matches [S1] and grouped forms like [S1, S4] or [S2; S3]; models sometimes pad: [ S1, S2 ].
_CITATION_GROUP = re.compile(r"\[\s*(S\d+(?:\s*[,;]\s*S\d+)*)\s*\]")
_LABEL = re.compile(r"S\d+")


class GroundingError(Exception):
    """The answer broke the citation contract and must not be shown as trustworthy."""


def extract_citation_labels(answer: str) -> list[str]:
    """Unique labels in first-appearance order."""
    seen: dict[str, None] = {}
    for group in _CITATION_GROUP.findall(answer):
        for label in _LABEL.findall(group):
            seen.setdefault(label, None)
    return list(seen)


def states_insufficient_evidence(answer: str) -> bool:
    normalised = " ".join(answer.lower().replace("\u2019", "'").split())
    return INSUFFICIENT_EVIDENCE_PHRASE in normalised


def validate_answer(answer: str, registry: PassageRegistry) -> GroundedAnswer:
    if not answer.strip():
        raise GroundingError("The assistant returned an empty answer.")

    labels = extract_citation_labels(answer)
    unknown = [label for label in labels if label not in registry]
    if unknown:
        raise GroundingError(
            f"The answer cites passages that were not retrieved: {', '.join(unknown)}."
        )

    insufficient = states_insufficient_evidence(answer)
    if not labels and not insufficient:
        raise GroundingError("The answer makes claims without citing any source passage.")

    citations = [
        Citation.from_passage(label, passage)
        for label in labels
        if (passage := registry.get(label)) is not None
    ]
    return GroundedAnswer(answer=answer, citations=citations, insufficient_evidence=insufficient)
