"""SQLAlchemy implementations of the domain repository ports.

CONCEPT: repository-pattern-ports. Each method maps between ORM rows and pure domain
models, so the domain never sees a `HoldingRow` and the database never sees a
`Holding`. This is the seam that lets us swap Postgres for anything else by writing a
new adapter against the same port.

These classes satisfy `PortfolioRepository` / `WatchlistRepository` structurally
(Protocols) — they don't inherit from them, but mypy checks the shape matches.
"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from portfoliopilot.adapters.db.orm import HoldingRow, WatchlistRow
from portfoliopilot.domain.models import Holding, Watchlist

# --- Mapping helpers: the single place row-shape and domain-shape meet --------------


def _to_holding(row: HoldingRow) -> Holding:
    return Holding(
        id=row.id,
        ticker=row.ticker,
        quantity=row.quantity,  # NUMERIC -> Decimal, precision preserved
        buy_price=row.buy_price,
        buy_date=row.buy_date,
    )


def _to_watchlist(row: WatchlistRow) -> Watchlist:
    # Re-run domain normalization/dedup on read: defends against any legacy/dirty rows
    # so the domain invariant always holds regardless of how data got into the table.
    return Watchlist.create(name=row.name, tickers=list(row.tickers))


class SqlAlchemyPortfolioRepository:
    """Postgres-backed holdings store. One instance per request-scoped session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_holding(self, holding: Holding, *, owner: str) -> Holding:
        row = HoldingRow(
            owner=owner,
            ticker=holding.ticker,
            quantity=holding.quantity,
            buy_price=holding.buy_price,
            buy_date=holding.buy_date,
        )
        self._session.add(row)
        # flush (not commit) assigns the autoincrement id while staying in the unit of
        # work; the surrounding session_scope commits atomically.
        await self._session.flush()
        return _to_holding(row)

    async def list_holdings(self, *, owner: str) -> list[Holding]:
        stmt = select(HoldingRow).where(HoldingRow.owner == owner).order_by(HoldingRow.id)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_holding(r) for r in rows]

    async def get_holding(self, holding_id: int, *, owner: str) -> Holding | None:
        stmt = select(HoldingRow).where(HoldingRow.id == holding_id, HoldingRow.owner == owner)
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_holding(row) if row is not None else None

    async def delete_holding(self, holding_id: int, *, owner: str) -> bool:
        stmt = delete(HoldingRow).where(HoldingRow.id == holding_id, HoldingRow.owner == owner)
        # A DELETE returns a CursorResult; rowcount tells us whether a row was removed.
        # `execute` is typed to return the generic Result, so we narrow it explicitly.
        result = cast(CursorResult[Any], await self._session.execute(stmt))
        return bool(result.rowcount)


class SqlAlchemyWatchlistRepository:
    """Postgres-backed watchlist store."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_watchlist(self, name: str, *, owner: str) -> Watchlist | None:
        stmt = select(WatchlistRow).where(WatchlistRow.owner == owner, WatchlistRow.name == name)
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_watchlist(row) if row is not None else None

    async def save_watchlist(self, watchlist: Watchlist, *, owner: str) -> Watchlist:
        # Upsert by (owner, name): update tickers if it exists, else insert.
        stmt = select(WatchlistRow).where(
            WatchlistRow.owner == owner, WatchlistRow.name == watchlist.name
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        if row is None:
            row = WatchlistRow(owner=owner, name=watchlist.name, tickers=list(watchlist.tickers))
            self._session.add(row)
        else:
            row.tickers = list(watchlist.tickers)
        await self._session.flush()
        return _to_watchlist(row)

    async def list_watchlists(self, *, owner: str) -> list[Watchlist]:
        stmt = select(WatchlistRow).where(WatchlistRow.owner == owner).order_by(WatchlistRow.name)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_watchlist(r) for r in rows]
