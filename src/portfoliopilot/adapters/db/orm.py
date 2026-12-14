"""SQLAlchemy ORM row types — the *database* shape (kept separate from the domain).

CONCEPT: repository-pattern-ports. These `*Row` classes are persistence detail. They
are intentionally NOT the domain models: the domain stays a pure Pydantic layer, and
the repository maps between the two. Keeping them separate means a schema change
(a new column, a renamed table) never forces a change to the business model, and vice
versa — the classic argument against "anemic ORM entities as your domain".

WHY money columns are Numeric(20, 4), not Float: the database must store money as exact
decimals for the same reason the domain uses `Decimal` — no binary rounding. asyncpg +
SQLAlchemy return Python `Decimal` for NUMERIC columns, so precision is preserved
end-to-end.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Embedding dimension — must match the Embedder adapters (Gemini gemini-embedding-001 asked for 768;
# the fake embedder also produces 768). Single source of truth for the vector column width.
EMBEDDING_DIM = 768


class Base(DeclarativeBase):
    """Declarative base for all ORM row types (Alembic autogenerate targets this)."""


class HoldingRow(Base):
    __tablename__ = "holdings"

    id: Mapped[int] = mapped_column(primary_key=True)
    # `owner` scopes rows to a user. Indexed because every query filters on it.
    owner: Mapped[str] = mapped_column(String(255), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    # Mapped[Decimal] is the *Python* type; Numeric(20, 4) is the *SQL* column type.
    # SQLAlchemy returns Decimal for NUMERIC, so money precision is preserved.
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 4))
    buy_price: Mapped[Decimal] = mapped_column(Numeric(20, 4))
    buy_date: Mapped[date] = mapped_column(Date)


class WatchlistRow(Base):
    __tablename__ = "watchlists"
    # A user can't have two watchlists with the same name.
    __table_args__ = (UniqueConstraint("owner", "name", name="uq_watchlist_owner_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(255), index=True)
    name: Mapped[str] = mapped_column(String(100))
    # Tickers stored as a Postgres text array. WHY an array column, not a child table:
    # a watchlist's tickers are a small, always-loaded-together value list with no
    # attributes of their own — an array keeps reads to a single row and matches the
    # immutable `tuple[Ticker, ...]` in the domain. Trade-off: you can't index/join on
    # individual tickers; acceptable at this scale (documented in the concept doc).
    tickers: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list)


# --- Phase 2: Tier-3 RAG corpus + Tier-2 knowledge base -----------------------------


class DocumentRow(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(20), index=True)
    title: Mapped[str] = mapped_column(String(500))
    doc_type: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(1000))
    full_text: Mapped[str] = mapped_column(Text)


class ChunkRow(Base):
    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    ticker: Mapped[str] = mapped_column(String(20), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    context: Mapped[str] = mapped_column(Text, default="")  # ADR-007 situating context
    # embed_text = context + text; embedded AND full-text indexed (contextual embeddings + BM25).
    embed_text: Mapped[str] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(200), nullable=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    # `tsv` (a generated tsvector) + its GIN index are created in the migration (SQL-level).


class FactRow(Base):
    __tablename__ = "facts"
    __table_args__ = (
        UniqueConstraint("ticker", "kind", "source", name="uq_fact_ticker_kind_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(20), index=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(1000), default="")
