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

from sqlalchemy import Date, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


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
