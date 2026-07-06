"""Dependency-injection providers — the composition root.

CONCEPT: FastAPI dependency injection (see docs/concepts/fastapi-di-versioning.md)

FastAPI's `Depends` is a lightweight DI container. Each provider here decides which
concrete adapter satisfies a domain port, and routers declare the *port* they need. This
is where the hexagonal wiring actually happens: swap an implementation (or, in tests,
override with a fake) by changing one provider — routers never change.

Why this matters for testing: `app.dependency_overrides[get_portfolio_repository] = ...`
lets the API integration tests inject in-memory fakes, so the whole HTTP stack (routing,
validation, serialization, DI) is exercised with zero Postgres and zero network.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from portfoliopilot.adapters.db.repository import (
    SqlAlchemyPortfolioRepository,
    SqlAlchemyWatchlistRepository,
)
from portfoliopilot.adapters.quotes.yfinance_provider import YFinanceQuoteProvider
from portfoliopilot.config import DEMO_OWNER
from portfoliopilot.domain.ports import (
    PortfolioRepository,
    QuoteProvider,
    WatchlistRepository,
)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a request-scoped session that commits on success, rolls back on error.

    CONCEPT: unit of work per request. The session factory is created once at startup
    (see app.py lifespan) and stored on `app.state`.
    """
    factory = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_portfolio_repository(
    session: AsyncSession = Depends(get_session),
) -> PortfolioRepository:
    """Return the holdings repository (Postgres adapter by default)."""
    return SqlAlchemyPortfolioRepository(session)


def get_watchlist_repository(
    session: AsyncSession = Depends(get_session),
) -> WatchlistRepository:
    """Return the watchlist repository (Postgres adapter by default)."""
    return SqlAlchemyWatchlistRepository(session)


def get_quote_provider() -> QuoteProvider:
    """Return the market-quote provider (yfinance by default; fake in tests)."""
    return YFinanceQuoteProvider()


def get_current_owner() -> str:
    """Return the current portfolio owner.

    Phase 1 is single-user demo mode, so this is a constant. Week C swaps this one
    provider for the authenticated OIDC principal — routers stay untouched.
    """
    return DEMO_OWNER
