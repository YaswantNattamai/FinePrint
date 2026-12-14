"""Query -> fused, ranked source passages (hybrid search), always scoped to one user."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.passages import SourcePassage


class PassageSearch(Protocol):
    async def vector_search(
        self, embedding: Sequence[float], *, user_id: uuid.UUID, limit: int, document_ids=None
    ) -> list[SourcePassage]: ...

    async def fulltext_search(
        self, query: str, *, user_id: uuid.UUID, limit: int, document_ids=None
    ) -> list[SourcePassage]: ...

    async def neighbors(
        self, chunk_id: uuid.UUID, *, user_id: uuid.UUID, radius: int
    ) -> list[SourcePassage]: ...


EmbedFn = Callable[[str], Awaitable[list[float]]]


class DocumentRetriever:
    def __init__(
        self,
        store: PassageSearch,
        embed: EmbedFn,
        *,
        candidates: int = 30,
        top_k: int = 8,
        rrf_k: int = 60,
    ) -> None:
        self._store = store
        self._embed = embed
        self._candidates = candidates
        self._top_k = top_k
        self._rrf_k = rrf_k

    async def search(
        self,
        query: str,
        *,
        user_id: uuid.UUID,
        document_ids: Sequence[uuid.UUID] | None = None,
        top_k: int | None = None,
    ) -> list[SourcePassage]:
        embedding = await self._embed(query)
        scope = {"user_id": user_id, "limit": self._candidates, "document_ids": document_ids}
        semantic, lexical = await asyncio.gather(
            self._store.vector_search(embedding, **scope),
            self._store.fulltext_search(query, **scope),
        )
        by_id = {p.chunk_id: p for p in [*lexical, *semantic]}
        fused = reciprocal_rank_fusion(
            [[p.chunk_id for p in semantic], [p.chunk_id for p in lexical]],
            k=self._rrf_k,
            limit=top_k or self._top_k,
        )
        return [by_id[chunk_id].model_copy(update={"score": score}) for chunk_id, score in fused]

    async def surrounding(
        self, chunk_id: uuid.UUID, *, user_id: uuid.UUID, radius: int = 1
    ) -> list[SourcePassage]:
        return await self._store.neighbors(chunk_id, user_id=user_id, radius=radius)
