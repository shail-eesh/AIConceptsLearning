"""Integration tests for the real Postgres repository adapter.

CONCEPT: fakes vs mocks — the counterpart to the fake tests. Fast unit tests use the
in-memory fake; these few integration tests exercise the *actual* SQL against a real
Postgres, catching mistakes a fake can't (bad column types, constraint violations,
array round-tripping). They are the reason we trust the fake elsewhere.

They SKIP automatically when no database is reachable (e.g. `docker compose up` hasn't
run), so the unit suite stays green on any machine. In CI a Postgres service container
makes them run for real.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from portfoliopilot.adapters.db.engine import create_engine, create_session_factory
from portfoliopilot.adapters.db.orm import Base
from portfoliopilot.adapters.db.repository import (
    SqlAlchemyPortfolioRepository,
    SqlAlchemyWatchlistRepository,
)
from portfoliopilot.domain.models import Holding, Watchlist

pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    """Provide a session against a real Postgres, creating/dropping the schema.

    Skips the whole test if the database can't be reached.
    """
    engine = create_engine()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except (SQLAlchemyError, OSError, ConnectionError) as exc:
        await engine.dispose()
        pytest.skip(f"Postgres not reachable for integration tests: {exc}")

    factory = create_session_factory(engine)
    try:
        async with factory() as s:
            yield s
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


async def test_holding_round_trips_through_postgres(session: AsyncSession) -> None:
    repo = SqlAlchemyPortfolioRepository(session)
    saved = await repo.add_holding(
        Holding(
            ticker="RELIANCE",
            quantity=Decimal("15"),
            buy_price=Decimal("2450.00"),
            buy_date=date(2024, 3, 12),
        ),
        owner="itest",
    )
    await session.commit()

    assert saved.id is not None
    fetched = await repo.get_holding(saved.id, owner="itest")
    assert fetched is not None
    # Decimal precision survives the DB round-trip (NUMERIC, not float).
    assert fetched.buy_price == Decimal("2450.0000")
    assert fetched.cost_basis == Decimal("36750.0000")


async def test_watchlist_array_round_trips(session: AsyncSession) -> None:
    repo = SqlAlchemyWatchlistRepository(session)
    await repo.save_watchlist(Watchlist.create("Core", ["TCS", "INFY"]), owner="itest")
    await session.commit()

    got = await repo.get_watchlist("Core", owner="itest")
    assert got is not None
    assert got.tickers == ("TCS", "INFY")
