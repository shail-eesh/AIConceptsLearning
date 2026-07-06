"""RAG corpus + Tier-2 knowledge base: documents, chunks (vector + FTS), facts

Revision ID: 0002_rag_kb
Revises: 0001_initial
Create Date: 2026-07-06

CONCEPT: embeddings & pgvector HNSW + contextual BM25 (ADR-003, ADR-007). Hand-written so
we can add the generated tsvector column, the HNSW vector index, and the GIN full-text index
— things Alembic autogenerate doesn't produce.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0002_rag_kb"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DIM = 768


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("ticker", sa.String(20), nullable=False, index=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("doc_type", sa.String(40), nullable=False),
        sa.Column("source", sa.String(1000), nullable=False),
        sa.Column("full_text", sa.Text, nullable=False),
    )

    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_id", sa.Integer,
                  sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("ticker", sa.String(20), nullable=False, index=True),
        sa.Column("ordinal", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("context", sa.Text, nullable=False, server_default=""),
        sa.Column("embed_text", sa.Text, nullable=False),
        sa.Column("page", sa.Integer, nullable=True),
        sa.Column("section", sa.String(200), nullable=True),
        sa.Column("embedding", Vector(_DIM), nullable=False),
    )

    # Contextual BM25: a generated tsvector over embed_text (context + chunk), GIN-indexed.
    op.execute(
        "ALTER TABLE chunks ADD COLUMN tsv tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', embed_text)) STORED"
    )
    op.execute("CREATE INDEX ix_chunks_tsv ON chunks USING GIN (tsv)")

    # HNSW index for vector search (ADR-003: better recall/latency than IVFFlat at our scale).
    # cosine ops since our embeddings are L2-normalized. m/ef_construction are documented
    # tunables; defaults are fine for the demo corpus.
    op.execute(
        "CREATE INDEX ix_chunks_embedding_hnsw ON chunks "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )

    op.create_table(
        "facts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("ticker", sa.String(20), nullable=False, index=True),
        sa.Column("kind", sa.String(40), nullable=False, index=True),
        sa.Column("attributes", JSONB, nullable=False),
        sa.Column("effective_date", sa.Date, nullable=True),
        sa.Column("source", sa.String(1000), nullable=False, server_default=""),
        sa.UniqueConstraint("ticker", "kind", "source", name="uq_fact_ticker_kind_source"),
    )


def downgrade() -> None:
    op.drop_table("facts")
    op.drop_table("chunks")
    op.drop_table("documents")
