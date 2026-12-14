"""Per-turn registry of every passage the agent was shown.

Labels (S1, S2, ...) are short and stable within a turn, so the model cites `[S3]`
instead of copying UUIDs (which LLMs mangle). The registry is also the allow-list
the grounding validator checks citations against.
"""

import uuid

from app.retrieval.passages import SourcePassage


class PassageRegistry:
    def __init__(self) -> None:
        self._by_label: dict[str, SourcePassage] = {}
        self._label_by_chunk: dict[uuid.UUID, str] = {}

    def register(self, passage: SourcePassage) -> str:
        existing = self._label_by_chunk.get(passage.chunk_id)
        if existing:
            return existing
        label = f"S{len(self._by_label) + 1}"
        self._by_label[label] = passage
        self._label_by_chunk[passage.chunk_id] = label
        return label

    def get(self, label: str) -> SourcePassage | None:
        return self._by_label.get(label)

    def chunk_id_for(self, label: str) -> uuid.UUID | None:
        passage = self._by_label.get(label)
        return passage.chunk_id if passage else None

    def label_for_chunk(self, chunk_id: uuid.UUID) -> str | None:
        return self._label_by_chunk.get(chunk_id)

    def __contains__(self, label: str) -> bool:
        return label in self._by_label

    def __len__(self) -> int:
        return len(self._by_label)
