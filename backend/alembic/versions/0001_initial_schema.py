"""initial schema: profiles, chats, documents, chunks (pgvector + full-text), RLS

Revision ID: 0001
Revises:
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = [
    "profiles",
    "chat_threads",
    "chat_messages",
    "source_documents",
    "document_chunks",
    "message_citations",  # last: references both chat_messages and document_chunks
]


def _uuid_pk() -> sa.Column:
    return sa.Column(
        "id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    # Supabase installs extensions into the `extensions` schema, which is on the search_path.
    op.execute("create extension if not exists vector with schema extensions")

    op.create_table(
        "profiles",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.Text, nullable=False),
        _created_at(),
    )

    op.create_table(
        "chat_threads",
        _uuid_pk(),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.Text, nullable=False, server_default="New chat"),
        _created_at(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_chat_threads_user_updated", "chat_threads", ["user_id", "updated_at"])

    op.create_table(
        "chat_messages",
        _uuid_pk(),
        sa.Column(
            "thread_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("chat_threads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("parts", pg.JSONB, nullable=False, server_default="[]"),
        sa.Column("usage", pg.JSONB),
        _created_at(),
        sa.CheckConstraint("role in ('user', 'assistant')", name="ck_chat_messages_role"),
    )
    op.create_index("ix_chat_messages_thread_created", "chat_messages", ["thread_id", "created_at"])

    op.create_table(
        "source_documents",
        _uuid_pk(),
        sa.Column("ticker", sa.Text, nullable=False),
        sa.Column("company_name", sa.Text, nullable=False),
        sa.Column("form", sa.Text, nullable=False),
        sa.Column("filing_date", sa.Date, nullable=False),
        sa.Column("report_date", sa.Date),
        sa.Column("fiscal_year", sa.Integer, nullable=False),
        sa.Column("accession_number", sa.Text, nullable=False, unique=True),
        sa.Column("source_url", sa.Text, nullable=False),
        sa.Column("markdown", sa.Text, nullable=False),
        _created_at(),
    )
    op.create_index(
        "ix_source_documents_ticker_year", "source_documents", ["ticker", "fiscal_year"]
    )

    op.create_table(
        "document_chunks",
        _uuid_pk(),
        sa.Column(
            "document_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("source_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("section", sa.Text),
        sa.Column("page_start", sa.Integer),
        sa.Column("page_end", sa.Integer),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("token_count", sa.Integer, nullable=False),
        sa.Column("metadata", pg.JSONB, nullable=False, server_default="{}"),
        sa.Column("embedding", Vector(1536), nullable=False),
        # Generated column: Postgres keeps the full-text vector in sync with `content`.
        sa.Column(
            "search_vector",
            pg.TSVECTOR,
            sa.Computed("to_tsvector('english', content)", persisted=True),
        ),
        _created_at(),
        sa.UniqueConstraint("document_id", "chunk_index"),
    )
    # HNSW for approximate nearest neighbour search with cosine distance (`<=>`).
    op.execute(
        "create index ix_document_chunks_embedding_hnsw on document_chunks "
        "using hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        "create index ix_document_chunks_search_vector on document_chunks using gin (search_vector)"
    )
    op.execute("create index ix_document_chunks_metadata on document_chunks using gin (metadata)")

    op.create_table(
        "message_citations",
        _uuid_pk(),
        sa.Column(
            "message_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("chat_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "chunk_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("document_chunks.id", ondelete="SET NULL"),
        ),
        sa.Column("label", sa.Text, nullable=False),
        sa.Column("excerpt", sa.Text, nullable=False),
        sa.Column("source", pg.JSONB, nullable=False),
        _created_at(),
    )
    op.create_index("ix_message_citations_message", "message_citations", ["message_id"])

    # RLS on, no policies: the browser's anon/authenticated roles get nothing through
    # Supabase's auto-generated REST API. All access goes through FastAPI, which connects
    # as the postgres role (bypasses RLS) and scopes every query to the verified user.
    for table in TABLES:
        op.execute(f"alter table {table} enable row level security")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
