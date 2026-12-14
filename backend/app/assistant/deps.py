import uuid
from dataclasses import dataclass, field

from app.grounding.registry import PassageRegistry
from app.retrieval.retriever import DocumentRetriever


@dataclass(frozen=True)
class UserDocument:
    """One of the user's ready documents, as the agent sees it: `D1`, `D2`, ..."""

    label: str
    id: uuid.UUID
    title: str
    doc_type: str
    page_count: int | None


@dataclass
class DocumentAgentDeps:
    """Everything one agent run may touch. Built fresh per chat turn — no globals."""

    user_id: uuid.UUID
    thread_id: uuid.UUID
    retriever: DocumentRetriever
    documents: list[UserDocument]
    registry: PassageRegistry = field(default_factory=PassageRegistry)
    searches: list[str] = field(default_factory=list)

    def document_ids_for(self, labels: list[str] | None) -> list[uuid.UUID] | None:
        """Map `["D1", "D3"]` to ids. Unknown labels are ignored; none left means all docs."""
        if not labels:
            return None
        by_label = {d.label: d.id for d in self.documents}
        ids = [
            by_label[label.strip().upper()] for label in labels if label.strip().upper() in by_label
        ]
        return ids or None

    def documents_overview(self) -> str:
        if not self.documents:
            return (
                "The user has not uploaded any documents yet (or they are still processing). "
                "Tell them to upload one on the Documents page; "
                "do not answer from general knowledge."
            )
        return "\n".join(
            f"- [{d.label}] {d.title} ({d.doc_type.replace('_', ' ')}"
            + (f", {d.page_count} pages" if d.page_count else "")
            + ")"
            for d in self.documents
        )
