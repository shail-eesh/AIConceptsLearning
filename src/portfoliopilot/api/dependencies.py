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

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from portfoliopilot.adapters.db.repository import (
    SqlAlchemyPortfolioRepository,
    SqlAlchemyWatchlistRepository,
)
from portfoliopilot.adapters.embeddings.fake import FakeEmbedder
from portfoliopilot.adapters.embeddings.gemini import GeminiEmbedder
from portfoliopilot.adapters.inmemory import InMemorySessionStore
from portfoliopilot.adapters.llm.litellm_provider import LiteLLMProvider
from portfoliopilot.adapters.llm.logging import LoggingLLMProvider
from portfoliopilot.adapters.observability.llm_tracing import TracingLLMProvider
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.adapters.quotes.yfinance_provider import YFinanceQuoteProvider
from portfoliopilot.adapters.ratelimit import InMemoryRateLimiter
from portfoliopilot.adapters.rerank import LexicalReranker
from portfoliopilot.adapters.vectorstore.chunks import HybridSearcher
from portfoliopilot.agents.chat.engine import ChatEngine, TurnEngine
from portfoliopilot.agents.codemode.engine import CodeModeEngine
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.rag.service import RagService
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import ToolContext, ToolRegistry
from portfoliopilot.api.security import Principal, get_principal
from portfoliopilot.config import get_settings
from portfoliopilot.domain.llm import LLMProvider
from portfoliopilot.domain.ports import (
    PortfolioRepository,
    QuoteProvider,
    SessionStore,
    WatchlistRepository,
)
from portfoliopilot.domain.rag import Embedder

# Process-wide singletons: the tool registry is built once, the in-memory session store
# must persist across requests, and the prompt library caches file reads. (Multi-worker
# deploys swap the session store for RedisSessionStore — see get_session_store.)
_registry = build_default_registry()
_session_store = InMemorySessionStore()
_prompt_library = PromptLibrary()
# In-memory rate limiter for dev/tests; swap for RedisRateLimiter in multi-worker deploys.
_rate_limiter = InMemoryRateLimiter()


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
    """Return the market-quote provider.

    yfinance by default; the deterministic fake when `USE_FAKE_QUOTES=true` (offline demo).
    Tests override this dependency directly with a fake regardless of config.
    """
    if get_settings().use_fake_quotes:
        return FakeQuoteProvider()
    return YFinanceQuoteProvider()


def get_current_owner(principal: Principal = Depends(get_principal)) -> str:
    """Return the current portfolio owner = the authenticated principal's subject.

    In demo mode `get_principal` auto-provisions the sandbox user, so this still returns
    the demo owner — but it's now driven by the (optional) JWT, exactly the swap promised
    in Step 5. Routers were never touched.
    """
    return principal.subject


async def enforce_rate_limit(
    principal: Principal = Depends(get_principal),
) -> None:
    """Reject a caller who exceeds the per-minute budget (ADR-004 cost-DoS defense)."""
    settings = get_settings()
    allowed = await _rate_limiter.allow(
        f"user:{principal.subject}", limit=settings.rate_limit_per_minute, window_seconds=60
    )
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded — slow down.",
        )


# --- Chat wiring (Step 10) ------------------------------------------------------------


def get_tool_registry() -> ToolRegistry:
    return _registry


def get_session_store() -> SessionStore:
    """Chat memory. In-memory here; swap for RedisSessionStore in multi-worker deploys."""
    return _session_store


def get_prompt_library() -> PromptLibrary:
    return _prompt_library


def get_llm_provider() -> LLMProvider:
    """The real LLM stack: LiteLLM wrapped in tracing + cost-logging decorators.

    Decorator order (outermost first): logging -> tracing -> LiteLLM. So every call gets a
    cost log line AND an OTel span, with no change to any call site.
    """
    return LoggingLLMProvider(TracingLLMProvider(LiteLLMProvider()))


def get_tool_context(
    portfolio_repo: PortfolioRepository = Depends(get_portfolio_repository),
    watchlist_repo: WatchlistRepository = Depends(get_watchlist_repository),
    quotes: QuoteProvider = Depends(get_quote_provider),
    owner: str = Depends(get_current_owner),
) -> ToolContext:
    """Bundle the dependencies a tool handler may use, scoped to the current request/user."""
    return ToolContext(
        portfolio_repo=portfolio_repo,
        watchlist_repo=watchlist_repo,
        quote_provider=quotes,
        owner=owner,
    )


def get_chat_engine(
    llm: LLMProvider = Depends(get_llm_provider),
    registry: ToolRegistry = Depends(get_tool_registry),
) -> TurnEngine:
    """The chat engine, wired to the large (synthesis) model and read-only tool scopes.

    `TOOL_EXECUTION_MODE` picks classic tool calling or Code Mode (ADR-009). Both get the
    *same* registry and the *same* read-only scopes. The mode changes how tools are
    orchestrated, never which tools are reachable.
    """
    settings = get_settings()
    if settings.tool_execution_mode == "code_mode":
        return CodeModeEngine(
            llm,
            registry,
            model=settings.llm_large_model,
            allowed_scopes=CHAT_ALLOWED_SCOPES,
            prompts=_prompt_library,
        )
    return ChatEngine(
        llm,
        registry,
        model=settings.llm_large_model,
        allowed_scopes=CHAT_ALLOWED_SCOPES,
    )


# --- RAG wiring (Phase 2) -------------------------------------------------------------


def get_embedder() -> Embedder:
    """Query-time embedder — MUST match the one used at ingestion (same vector space)."""
    return FakeEmbedder() if get_settings().use_fake_embeddings else GeminiEmbedder()


def get_rag_service(
    request: Request,
    embedder: Embedder = Depends(get_embedder),
    llm: LLMProvider = Depends(get_llm_provider),
) -> RagService:
    """Assemble the Tier-3 pipeline. The searcher uses fresh sessions (read-only)."""
    searcher = HybridSearcher(request.app.state.session_factory)
    return RagService(
        embedder,
        searcher,
        LexicalReranker(),
        llm,
        model=get_settings().llm_large_model,
    )
