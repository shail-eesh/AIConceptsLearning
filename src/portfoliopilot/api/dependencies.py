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

from portfoliopilot.adapters.cache.semantic import InMemorySemanticCache
from portfoliopilot.adapters.classifier.gemini_decisions import GeminiDecisionsClassifier
from portfoliopilot.adapters.classifier.llm_classifier import LLMClassifier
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
from portfoliopilot.adapters.vectorstore.catalog import CorpusCatalog
from portfoliopilot.adapters.vectorstore.chunks import HybridSearcher
from portfoliopilot.adapters.vectorstore.facts import FactRepository
from portfoliopilot.agents.chat.engine import ChatEngine, TurnEngine
from portfoliopilot.agents.codemode.engine import CodeModeEngine
from portfoliopilot.agents.codemode.mcp_bridge import MCPServerLike, register_mcp_server
from portfoliopilot.agents.orchestrator.turn import TurnDeps, TurnOrchestrator
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.rag.service import RagService
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import ToolContext, ToolRegistry, ToolScope
from portfoliopilot.api.security import Principal, get_principal
from portfoliopilot.config import get_settings
from portfoliopilot.domain.llm import LLMProvider
from portfoliopilot.domain.ports import (
    PortfolioRepository,
    QuoteProvider,
    SessionStore,
    TextClassifier,
    WatchlistRepository,
)
from portfoliopilot.domain.rag import Embedder, Fact

# Process-wide singletons: the tool registry is built once, the in-memory session store
# must persist across requests, and the prompt library caches file reads. (Multi-worker
# deploys swap the session store for RedisSessionStore — see get_session_store.)
_registry = build_default_registry()
_session_store = InMemorySessionStore()
_prompt_library = PromptLibrary()
# In-memory rate limiter for dev/tests; swap for RedisRateLimiter in multi-worker deploys.
_rate_limiter = InMemoryRateLimiter()
# Semantic cache shared across requests (Redis is the multi-worker store; same interface).
_semantic_cache = InMemorySemanticCache()
# Cache epoch: bumping it invalidates every cached answer at once (the data-changed signal).
_cache_epoch = 0
# The orchestrator's registry = the chat tools + the news MCP server's tools. Built lazily
# because registering MCP tools is async (list_tools() over the protocol).
_agent_registry: ToolRegistry | None = None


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
    return build_chat_engine(llm, registry)


def build_chat_engine(llm: LLMProvider, registry: ToolRegistry) -> TurnEngine:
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


# --- Turn orchestrator wiring (explainable demo) ---------------------------------------


def get_news_server() -> MCPServerLike:
    """The news MCP server, called in-process through the MCP tool API.

    In-process keeps the demo fast; the calls are the same `list_tools()` / `call_tool()`
    an MCP client makes over stdio. A remote server would sit behind a `ClientSession`.
    """
    from mcp_servers.news_mcp.server import mcp

    return mcp


async def get_agent_registry(
    news: MCPServerLike = Depends(get_news_server),
) -> ToolRegistry:
    """Chat tools + MCP news tools, registered once with a read scope (least privilege)."""
    global _agent_registry
    if _agent_registry is None:
        registry = build_default_registry()
        await register_mcp_server(registry, news, scope=ToolScope.MARKET_READ)
        _agent_registry = registry
    return _agent_registry


def get_semantic_cache() -> InMemorySemanticCache:
    return _semantic_cache


def bump_cache_epoch() -> int:
    """Invalidate all cached answers (entries from older epochs are ignored, then expire)."""
    global _cache_epoch
    _cache_epoch += 1
    return _cache_epoch


def get_corpus_catalog(request: Request) -> CorpusCatalog:
    return CorpusCatalog(request.app.state.session_factory)


def get_llm_live() -> bool:
    """Live LLM vs offline mode. A dependency so tests can force either mode."""
    return get_settings().llm_live


_advice_classifier: TextClassifier | None = None
_advice_classifier_kind: str | None = None


def get_advice_classifier(
    llm: LLMProvider = Depends(get_llm_provider),
) -> TextClassifier | None:
    """The advice guardrail's classifier (ADR-010), built once per setting."""
    global _advice_classifier, _advice_classifier_kind
    settings = get_settings()
    kind = settings.advice_classifier
    if kind != _advice_classifier_kind:
        if kind == "gemini_decisions" and settings.google_api_key:
            _advice_classifier = GeminiDecisionsClassifier(settings.google_api_key)
        elif kind == "llm":
            prompt = _prompt_library.load("advice_classifier")
            _advice_classifier = LLMClassifier(llm, settings.llm_small_model, prompt.text)
        else:
            _advice_classifier = None
        _advice_classifier_kind = kind
    return _advice_classifier


def get_turn_orchestrator(
    request: Request,
    live: bool = Depends(get_llm_live),
    ctx: ToolContext = Depends(get_tool_context),
    llm: LLMProvider = Depends(get_llm_provider),
    embedder: Embedder = Depends(get_embedder),
    registry: ToolRegistry = Depends(get_agent_registry),
    news: MCPServerLike = Depends(get_news_server),
    cache: InMemorySemanticCache = Depends(get_semantic_cache),
    advice_classifier: TextClassifier | None = Depends(get_advice_classifier),
) -> TurnOrchestrator:
    settings = get_settings()
    # getattr: API tests run without the lifespan (no DB); paths that need it then fail loudly.
    factory = getattr(request.app.state, "session_factory", None)

    async def fact_lookup(ticker: str, kind: str) -> list[Fact]:
        if factory is None:
            return []
        async with factory() as session:
            return await FactRepository(session).lookup(ticker, kind)

    return TurnOrchestrator(
        TurnDeps(
            live=live,
            llm=llm,
            small_model=settings.llm_small_model,
            large_model=settings.llm_large_model,
            # Chat keeps its original registry (no news tools), exactly as before.
            chat_engine=lambda metered: build_chat_engine(metered, _registry),
            registry=registry,
            tool_ctx=ctx,
            embedder=embedder,
            embedder_name=(
                "Fake embedder (offline, deterministic)"
                if settings.use_fake_embeddings
                else "Gemini embeddings"
            ),
            searcher=HybridSearcher(factory),  # type: ignore[arg-type]
            reranker=LexicalReranker(),
            fact_lookup=fact_lookup,
            news_server=news,
            cache=cache,
            prompts=_prompt_library,
            allowed_scopes=CHAT_ALLOWED_SCOPES,
            cache_epoch=_cache_epoch,
            advice_classifier=advice_classifier,
            advice_threshold=settings.advice_threshold,
        )
    )
