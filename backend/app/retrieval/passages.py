import uuid

from pydantic import BaseModel


class SourcePassage(BaseModel):
    """A retrieved chunk plus the document metadata needed to cite it."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    document_title: str
    doc_type: str
    section: str | None
    page_start: int | None
    page_end: int | None
    content: str
    score: float = 0.0

    @property
    def page_label(self) -> str:
        if self.page_start is None:
            return "page n/a"
        if self.page_end in (None, self.page_start):
            return f"p. {self.page_start}"
        return f"pp. {self.page_start}-{self.page_end}"
