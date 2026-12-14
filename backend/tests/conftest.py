"""Unit tests never touch the network or a database.

Dummy settings are provided here (test-only) so `app.config.settings` can be constructed.
"""

import os
import uuid

import pytest

for key, value in {
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_ANON_KEY": "test-anon",
    "SUPABASE_SERVICE_ROLE_KEY": "test-service",
    "DATABASE_URL": "postgresql://postgres:pw@localhost:5432/postgres",
    "OPENAI_API_KEY": "sk-test",
}.items():
    os.environ.setdefault(key, value)

from app.retrieval.passages import SourcePassage  # noqa: E402

USER_ID = uuid.UUID(int=42)
OTHER_USER_ID = uuid.UUID(int=43)


def make_passage(n: int = 1, **overrides) -> SourcePassage:
    values = {
        "chunk_id": uuid.UUID(int=n),
        "document_id": uuid.UUID(int=1000),
        "chunk_index": n,
        "document_title": "Apartment lease – 12 Oak Street",
        "doc_type": "lease",
        "section": "7. Security Deposit",
        "page_start": 2 + n,
        "page_end": 2 + n,
        "content": f"Passage {n}: The deposit of $1,800 is returned within 21 days.",
    }
    return SourcePassage(**(values | overrides))


@pytest.fixture
def passage_factory():
    return make_passage
