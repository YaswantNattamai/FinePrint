"""The two bounded retrieval queries (semantic + lexical) and neighbour lookup.

Every query takes `user_id` as a required argument and filters on it: a user can only ever
retrieve their own documents. There is no code path that searches across users.

Why the semantic leg is an exact scan, not HNSW: an approximate index finds the nearest
`ef_search` chunks across ALL users first and applies `WHERE user_id = ...` afterwards, so for
any one user it can return few or zero rows. A user owns at most a few thousand chunks, so an
exact cosine scan over just their rows (narrowed by the btree index on user_id) is fast and has
perfect recall. The MATERIALIZED CTE stops the planner from pushing ORDER BY into an index.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.retrieval.passages import SourcePassage

_COLUMNS = """
    c.id AS chunk_id, c.document_id, c.chunk_index, c.section, c.page_start, c.page_end,
    c.content, d.title AS document_title, d.doc_type
"""

_FILTERS = """
    c.user_id = :user_id
    AND (CAST(:document_ids AS uuid[]) IS NULL
         OR c.document_id = ANY(CAST(:document_ids AS uuid[])))
"""


def vector_literal(embedding: Sequence[float]) -> str:
    return "[" + ",".join(f"{x:.7f}" for x in embedding) + "]"


def _params(user_id: uuid.UUID, document_ids: Sequence[uuid.UUID] | None) -> dict:
    return {"user_id": user_id, "document_ids": list(document_ids) if document_ids else None}


class PassageStore:
    """Postgres-backed search legs. Each call uses its own short-lived session."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    async def vector_search(
        self,
        embedding: Sequence[float],
        *,
        user_id: uuid.UUID,
        limit: int,
        document_ids: Sequence[uuid.UUID] | None = None,
    ) -> list[SourcePassage]:
        sql = text(f"""
            WITH mine AS MATERIALIZED (
                SELECT {_COLUMNS}, c.embedding <=> CAST(:embedding AS vector) AS distance
                FROM document_chunks c JOIN documents d ON d.id = c.document_id
                WHERE {_FILTERS}
            )
            SELECT *, 1 - distance AS score FROM mine ORDER BY distance LIMIT :limit
        """)
        params = {"embedding": vector_literal(embedding), "limit": limit}
        params |= _params(user_id, document_ids)
        async with self._sessions() as session:
            rows = (await session.execute(sql, params)).mappings().all()
        return [SourcePassage(**{k: v for k, v in row.items() if k != "distance"}) for row in rows]

    async def fulltext_search(
        self,
        query: str,
        *,
        user_id: uuid.UUID,
        limit: int,
        document_ids: Sequence[uuid.UUID] | None = None,
    ) -> list[SourcePassage]:
        sql = text(f"""
            SELECT {_COLUMNS}, ts_rank_cd(c.search_vector, q) AS score
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id,
                 websearch_to_tsquery('english', :query) q
            WHERE c.search_vector @@ q AND {_FILTERS}
            ORDER BY score DESC
            LIMIT :limit
        """)
        params = {"query": query, "limit": limit} | _params(user_id, document_ids)
        async with self._sessions() as session:
            rows = (await session.execute(sql, params)).mappings().all()
        return [SourcePassage(**row) for row in rows]

    async def neighbors(
        self, chunk_id: uuid.UUID, *, user_id: uuid.UUID, radius: int
    ) -> list[SourcePassage]:
        sql = text(f"""
            WITH target AS (
                SELECT document_id, chunk_index FROM document_chunks
                WHERE id = :id AND user_id = :user_id
            )
            SELECT {_COLUMNS}, 0.0 AS score
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            JOIN target t ON t.document_id = c.document_id
            WHERE c.user_id = :user_id
              AND c.chunk_index BETWEEN t.chunk_index - :radius AND t.chunk_index + :radius
            ORDER BY c.chunk_index
        """)
        params = {"id": chunk_id, "user_id": user_id, "radius": radius}
        async with self._sessions() as session:
            rows = (await session.execute(sql, params)).mappings().all()
        return [SourcePassage(**row) for row in rows]

    async def document_chunks(
        self, document_id: uuid.UUID, *, user_id: uuid.UUID, limit: int
    ) -> list[SourcePassage]:
        """A document's chunks in reading order (used to write its key-terms summary)."""
        sql = text(f"""
            SELECT {_COLUMNS}, 0.0 AS score
            FROM document_chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.user_id = :user_id AND c.document_id = :document_id
            ORDER BY c.chunk_index
            LIMIT :limit
        """)
        params = {"document_id": document_id, "user_id": user_id, "limit": limit}
        async with self._sessions() as session:
            rows = (await session.execute(sql, params)).mappings().all()
        return [SourcePassage(**row) for row in rows]
