import uuid

from app.retrieval.retriever import DocumentRetriever
from tests.conftest import OTHER_USER_ID, USER_ID, make_passage


class FakeStore:
    """In-memory stand-in for PassageStore that enforces the same user scoping as the SQL."""

    def __init__(self, semantic, lexical, owner: uuid.UUID = USER_ID):
        self.semantic, self.lexical, self.owner = semantic, lexical, owner
        self.calls: list[tuple] = []

    def _scoped(self, passages, user_id, document_ids):
        if user_id != self.owner:
            return []
        if document_ids:
            return [p for p in passages if p.document_id in document_ids]
        return passages

    async def vector_search(self, embedding, *, user_id, limit, document_ids=None):
        self.calls.append(("vector", tuple(embedding), user_id, limit, document_ids))
        return self._scoped(self.semantic, user_id, document_ids)

    async def fulltext_search(self, query, *, user_id, limit, document_ids=None):
        self.calls.append(("fulltext", query, user_id, limit, document_ids))
        return self._scoped(self.lexical, user_id, document_ids)

    async def neighbors(self, chunk_id, *, user_id, radius):
        return self._scoped(self.semantic, user_id, None)


async def fake_embed(text: str) -> list[float]:
    return [0.1, 0.2]


async def test_hybrid_search_fuses_both_legs_and_passes_user_scope():
    a, b, c = make_passage(1), make_passage(2), make_passage(3)
    store = FakeStore(semantic=[a, b], lexical=[b, c])
    retriever = DocumentRetriever(store, fake_embed, candidates=10, top_k=3)

    results = await retriever.search("deposit", user_id=USER_ID)

    assert [p.chunk_id for p in results] == [b.chunk_id, a.chunk_id, c.chunk_id]
    assert all(p.score > 0 for p in results)
    assert store.calls[0] == ("vector", (0.1, 0.2), USER_ID, 10, None)
    assert store.calls[1] == ("fulltext", "deposit", USER_ID, 10, None)


async def test_other_users_get_nothing():
    store = FakeStore(semantic=[make_passage(1)], lexical=[make_passage(2)])
    retriever = DocumentRetriever(store, fake_embed)
    assert await retriever.search("deposit", user_id=OTHER_USER_ID) == []


async def test_document_filter_is_forwarded():
    lease = make_passage(1, document_id=uuid.UUID(int=7))
    policy = make_passage(2, document_id=uuid.UUID(int=8))
    retriever = DocumentRetriever(FakeStore([lease, policy], []), fake_embed)
    results = await retriever.search("q", user_id=USER_ID, document_ids=[uuid.UUID(int=8)])
    assert [p.chunk_id for p in results] == [policy.chunk_id]


async def test_top_k_limits_results():
    passages = [make_passage(i) for i in range(1, 6)]
    retriever = DocumentRetriever(FakeStore(passages, []), fake_embed, top_k=2)
    assert len(await retriever.search("q", user_id=USER_ID)) == 2
