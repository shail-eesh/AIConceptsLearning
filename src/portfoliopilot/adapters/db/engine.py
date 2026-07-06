"""Async SQLAlchemy engine + session factory.

CONCEPT: connection lifecycle. One `AsyncEngine` per process (it owns the connection
pool); many short-lived `AsyncSession`s per request. FastAPI will dependency-inject a
session scoped to each request (Step 5).

WHY `expire_on_commit=False`: by default SQLAlchemy expires ORM instances after commit,
so touching an attribute triggers a fresh SELECT. Since we map rows to immutable domain
models *before* returning and don't reuse ORM objects post-commit, disabling expiry
avoids surprise lazy-loads on a closed async session.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from portfoliopilot.config import get_settings


def create_engine(database_url: str | None = None) -> AsyncEngine:
    """Create the async engine. `database_url` override is handy for tests."""
    url = database_url or get_settings().database_url
    # pool_pre_ping guards against stale pooled connections (e.g. after DB restart).
    return create_async_engine(url, pool_pre_ping=True, future=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build the session factory bound to an engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


async def session_scope(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield a session that commits on success and rolls back on error.

    CONCEPT: unit of work. All writes in one logical operation share a session and
    commit or roll back together — atomicity without scattering commit() calls.
    """
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
