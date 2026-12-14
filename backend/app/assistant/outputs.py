import uuid

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.retrieval.passages import SourcePassage


class Citation(BaseModel):
    """What the frontend needs to render a citation chip and its source passage."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    label: str
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    doc_type: str
    section: str | None
    page: str
    page_number: int | None
    excerpt: str

    @classmethod
    def from_passage(cls, label: str, passage: SourcePassage) -> "Citation":
        return cls(
            label=label,
            chunk_id=passage.chunk_id,
            document_id=passage.document_id,
            document_title=passage.document_title,
            doc_type=passage.doc_type,
            section=passage.section,
            page=passage.page_label,
            page_number=passage.page_start,
            excerpt=passage.content,
        )


class GroundedAnswer(BaseModel):
    answer: str
    citations: list[Citation]
    insufficient_evidence: bool
