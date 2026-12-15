"""FastAPI application factory + lifespan.

CONCEPT: fastapi-di-versioning. `create_app()` is the composition root: it builds the
engine/session factory once, stores them on `app.state` for the request-scoped session
dependency to use, and mounts the versioned routers. Using a factory (not a module-level
`app = FastAPI()`) makes the app easy to construct with test settings.

Run locally:  uv run uvicorn portfoliopilot.api.app:app --reload
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from portfoliopilot.adapters.db.engine import create_engine, create_session_factory
from portfoliopilot.adapters.observability.tracing import (
    instrument_fastapi,
    instrument_sqlalchemy,
)
from portfoliopilot.api import security
from portfoliopilot.api.routers import agent_admin, ask, chat, pnl, portfolio, watchlist


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the DB engine on startup, dispose it on shutdown.

    The engine lazily opens connections on first use, so constructing it here is cheap
    and doesn't require the database to be up until an endpoint actually hits it.
    """
    engine = create_engine()
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    # Auto-span every SQL statement (needs the engine, so wired here in the lifespan).
    instrument_sqlalchemy(engine)
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="PortfolioPilot API",
        version="0.1.0",
        summary="AI portfolio assistant — Tier-1 deterministic portfolio & P&L (F1).",
        lifespan=lifespan,
    )

    @app.get("/health", tags=["meta"])
    async def health() -> dict[str, str]:
        """Liveness probe — no dependencies, always cheap."""
        return {"status": "ok"}

    app.include_router(security.router)
    app.include_router(chat.router)
    app.include_router(portfolio.router)
    app.include_router(watchlist.router)
    app.include_router(pnl.router)
    app.include_router(ask.router)
    app.include_router(agent_admin.router)
    # The teaching UI's JS/CSS (plain files, no build step).
    static_dir = Path(__file__).resolve().parent / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Auto-span every HTTP request (ADR-005). Safe no-op export when no collector is set.
    instrument_fastapi(app)
    return app


# Module-level instance for `uvicorn portfoliopilot.api.app:app`.
app = create_app()
