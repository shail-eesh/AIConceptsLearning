"""Tests for the tool registry: scope enforcement, arg validation, real computation.

All offline: fakes for repos + quotes, no LLM involved (the registry is the LLM-to-domain
bridge; here we test the domain-facing half directly).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import (
    ToolArgsError,
    ToolContext,
    ToolPermissionError,
    ToolScope,
)
from portfoliopilot.domain.models import Holding, Watchlist

OWNER = "demo-user"


async def _context() -> ToolContext:
    portfolio = InMemoryPortfolioRepository()
    watchlist = InMemoryWatchlistRepository()
    await portfolio.add_holding(
        Holding(
            ticker="TCS",
            quantity=Decimal("10"),
            buy_price=Decimal("3000"),
            buy_date=date(2024, 1, 1),
        ),
        owner=OWNER,
    )
    await watchlist.save_watchlist(Watchlist.create("My Watchlist", ["INFY"]), owner=OWNER)
    return ToolContext(
        portfolio_repo=portfolio,
        watchlist_repo=watchlist,
        quote_provider=FakeQuoteProvider(),
        owner=OWNER,
    )


class TestScopeEnforcement:
    def test_specs_filtered_by_allowlist(self) -> None:
        registry = build_default_registry()
        # Only portfolio:read tools are visible when market:read is withheld.
        names = {s.name for s in registry.specs({ToolScope.PORTFOLIO_READ})}
        assert names == {"get_holdings", "compute_pnl", "get_watchlist"}
        assert "get_quotes" not in names  # needs market:read

    def test_chat_allowlist_exposes_all_four_tools(self) -> None:
        registry = build_default_registry()
        assert len(registry.specs(CHAT_ALLOWED_SCOPES)) == 4

    async def test_invoke_denies_tool_outside_allowlist(self) -> None:
        registry = build_default_registry()
        ctx = await _context()
        # get_quotes needs market:read; deny it.
        with pytest.raises(ToolPermissionError):
            await registry.invoke(
                "get_quotes", {"tickers": ["TCS"]}, ctx, allowed={ToolScope.PORTFOLIO_READ}
            )

    async def test_invoke_denies_unknown_tool(self) -> None:
        registry = build_default_registry()
        ctx = await _context()
        with pytest.raises(ToolPermissionError):
            await registry.invoke("drop_database", {}, ctx, allowed=CHAT_ALLOWED_SCOPES)


class TestArgValidation:
    async def test_invalid_args_raise_tool_args_error(self) -> None:
        registry = build_default_registry()
        ctx = await _context()
        # get_quotes requires a non-empty tickers list.
        with pytest.raises(ToolArgsError):
            await registry.invoke("get_quotes", {"tickers": []}, ctx, allowed=CHAT_ALLOWED_SCOPES)


class TestHandlersComputeRealNumbers:
    async def test_compute_pnl_returns_deterministic_numbers(self) -> None:
        registry = build_default_registry()
        ctx = await _context()
        result = await registry.invoke(
            "compute_pnl", {"worst_first": True}, ctx, allowed=CHAT_ALLOWED_SCOPES
        )
        # TCS 10 @ 3000 = 30000 cost; fake price 3980 -> mv 39800 -> pnl 9800.
        assert '"total_unrealized_pnl": "9800.00"' in result or '"9800"' in result

    async def test_get_holdings_lists_seeded_holding(self) -> None:
        registry = build_default_registry()
        ctx = await _context()
        result = await registry.invoke("get_holdings", {}, ctx, allowed=CHAT_ALLOWED_SCOPES)
        assert "TCS" in result

    async def test_get_watchlist_default_name(self) -> None:
        registry = build_default_registry()
        ctx = await _context()
        result = await registry.invoke("get_watchlist", {}, ctx, allowed=CHAT_ALLOWED_SCOPES)
        assert "INFY" in result
        assert '"found": true' in result
