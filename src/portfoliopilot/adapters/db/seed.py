"""Seed the synthetic demo portfolio + watchlist.

Run after migrations:  uv run python -m portfoliopilot.adapters.db.seed

CONCEPT: synthetic data only (CLAUDE.md hard rule #10). These holdings are invented —
plausible NSE tickers with made-up quantities, buy prices, and dates. No real broker
data, no advice. The point is a realistic-looking portfolio to demo P&L and chat
against. Running the seed is idempotent-ish: it clears the demo owner's rows first so
re-running gives a clean, known state (useful for the public "reset demo data" button).
"""

from __future__ import annotations

import asyncio
from datetime import date
from decimal import Decimal

from sqlalchemy import delete

from portfoliopilot.adapters.db.engine import create_engine, create_session_factory
from portfoliopilot.adapters.db.orm import HoldingRow, WatchlistRow
from portfoliopilot.adapters.db.repository import (
    SqlAlchemyPortfolioRepository,
    SqlAlchemyWatchlistRepository,
)
from portfoliopilot.config import DEMO_OWNER
from portfoliopilot.domain.models import Holding, Watchlist

# (ticker, quantity, buy_price, buy_date) — invented lots.
_DEMO_HOLDINGS: list[tuple[str, str, str, date]] = [
    ("RELIANCE", "15", "2450.00", date(2024, 3, 12)),
    ("TCS", "10", "3550.50", date(2024, 1, 20)),
    ("INFY", "25", "1480.75", date(2023, 11, 5)),
    ("HDFCBANK", "20", "1520.00", date(2024, 5, 18)),
    ("ICICIBANK", "30", "980.25", date(2024, 2, 9)),
    ("SBIN", "40", "620.10", date(2023, 12, 1)),
    ("ITC", "50", "435.60", date(2024, 4, 22)),
    ("LT", "8", "3320.00", date(2024, 6, 3)),
    ("BHARTIARTL", "18", "1150.40", date(2024, 3, 28)),
    ("HINDUNILVR", "12", "2380.00", date(2023, 10, 14)),
    ("TATAMOTORS", "35", "780.90", date(2024, 5, 2)),
    ("M&M", "14", "1690.00", date(2024, 1, 8)),
]

_DEMO_WATCHLIST = Watchlist.create(
    "My Watchlist",
    ["ADANIENT", "WIPRO", "MARUTI", "SUNPHARMA", "ASIANPAINT"],
)


async def seed(owner: str = DEMO_OWNER) -> None:
    engine = create_engine()
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            # Clean slate for the demo owner (reset-demo-data semantics).
            await session.execute(delete(HoldingRow).where(HoldingRow.owner == owner))
            await session.execute(delete(WatchlistRow).where(WatchlistRow.owner == owner))
            await session.commit()

            portfolio = SqlAlchemyPortfolioRepository(session)
            for ticker, qty, price, bought in _DEMO_HOLDINGS:
                await portfolio.add_holding(
                    Holding(
                        ticker=ticker,
                        quantity=Decimal(qty),
                        buy_price=Decimal(price),
                        buy_date=bought,
                    ),
                    owner=owner,
                )

            watchlists = SqlAlchemyWatchlistRepository(session)
            await watchlists.save_watchlist(_DEMO_WATCHLIST, owner=owner)
            await session.commit()
        print(f"Seeded {len(_DEMO_HOLDINGS)} holdings + 1 watchlist for '{owner}'.")
    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()
