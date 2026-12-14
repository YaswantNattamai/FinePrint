"""Fine Print: user-uploaded documents replace the shared SEC corpus.

- drops the SEC corpus tables (source_documents, document_chunks) and SEC-era chats
- documents: owned by a user, original file in Supabase Storage, processing status, summary
- document_chunks: carries user_id; no HNSW index (per-user search is an exact scan, see
  app/retrieval/queries.py for why)
- private Storage bucket `documents`

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
ALLOWED_MIME_TYPES = ["application/pdf", "image/png", "image/jpeg", "image/webp", "text/plain"]


def _uuid_pk() -> sa.Column:
    return sa.Column(
        "id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    # Pre-launch pivot: SEC chats cite SEC chunks that no longer exist, so they go too.
    op.drop_table("message_citations")
    op.drop_table("document_chunks")
    op.drop_table("source_documents")
    op.execute("delete from chat_threads")

    op.create_table(
        "documents",
        _uuid_pk(),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("doc_type", sa.Text, nullable=False, server_default="other"),
        sa.Column("filename", sa.Text, nullable=False),
        sa.Column("mime_type", sa.Text, nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("storage_path", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="processing"),
        sa.Column("error", sa.Text),
        sa.Column("page_count", sa.Integer),
        sa.Column("summary", pg.JSONB),
        _created_at(),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status in ('processing', 'ready', 'failed')", name="ck_documents_status"
        ),
    )
    op.create_index("ix_documents_user_created", "documents", ["user_id", "created_at"])

    op.create_table(
        "document_chunks",
        _uuid_pk(),
        sa.Column(
            "document_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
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
        sa.Column(
            "search_vector",
            pg.TSVECTOR,
            sa.Computed("to_tsvector('english', content)", persisted=True),
        ),
        _created_at(),
        sa.UniqueConstraint("document_id", "chunk_index"),
    )
    op.create_index(
        "ix_document_chunks_user_document", "document_chunks", ["user_id", "document_id"]
    )
    op.execute(
        "create index ix_document_chunks_search_vector on document_chunks using gin (search_vector)"
    )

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

    for table in ("documents", "document_chunks", "message_citations"):
        op.execute(f"alter table {table} enable row level security")

    # Private bucket for original files. Only the backend (service role) reads or writes it.
    # Guarded so the migration still runs on plain Postgres (no `storage` schema) in CI.
    mime_types = ", ".join(f"'{m}'" for m in ALLOWED_MIME_TYPES)
    op.execute(f"""
        do $$
        begin
          if exists (select 1 from information_schema.schemata where schema_name = 'storage') then
            insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
            values ('documents', 'documents', false, {MAX_UPLOAD_BYTES}, array[{mime_types}])
            on conflict (id) do nothing;
          end if;
        end $$;
    """)


def downgrade() -> None:
    # A product pivot, not a reversible tweak: user uploads can't be mapped back to SEC filings.
    raise NotImplementedError("0002 is one-way. Restore from a backup to return to the SEC schema.")
