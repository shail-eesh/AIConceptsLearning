"""The four F2 portfolio tools + a default registry builder.

CONCEPT: tool-registry-scopes. Each tool is a thin wrapper: validate args (done by the
registry), call the deterministic domain, return JSON-safe data. Critically, the numbers
in these results come from `domain/pnl.py` and the repositories — **never** from the LLM
(hard rule #1). The model chooses *which* tool and *with what args*; the tool computes.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from portfoliopilot.agents.runtime.approvals import OrderDraft, default_approval_queue
from portfoliopilot.agents.tools.registry import (
    Tool,
    ToolContext,
    ToolRegistry,
    ToolScope,
)
from portfoliopilot.domain.pnl import compute_portfolio_pnl, sort_by_performance

# --- Argument models (also generate the JSON Schema shown to the model) --------------


class NoArgs(BaseModel):
    """For tools that take no arguments."""


class GetQuotesArgs(BaseModel):
    tickers: list[str] = Field(min_length=1, description="NSE tickers, e.g. ['TCS','INFY']")


class ComputePnLArgs(BaseModel):
    worst_first: bool = Field(
        default=True,
        description="Order positions worst-performing first (by unrealized P&L %).",
    )


class GetWatchlistArgs(BaseModel):
    name: str = Field(default="My Watchlist", description="Watchlist name.")


class PlaceOrderArgs(BaseModel):
    ticker: str = Field(description="NSE ticker, e.g. 'TCS'.")
    side: Literal["buy", "sell"] = Field(description="Order side.")
    quantity: Decimal = Field(gt=0, description="Number of shares (must be positive).")


# --- Handlers ------------------------------------------------------------------------


async def _get_holdings(_args: BaseModel, ctx: ToolContext) -> Any:
    holdings = await ctx.portfolio_repo.list_holdings(owner=ctx.owner)
    return [h.model_dump(mode="json") for h in holdings]


async def _get_quotes(args: BaseModel, ctx: ToolContext) -> Any:
    assert isinstance(args, GetQuotesArgs)
    quotes = await ctx.quote_provider.get_quotes(args.tickers)
    return {ticker: q.model_dump(mode="json") for ticker, q in quotes.items()}


async def _compute_pnl(args: BaseModel, ctx: ToolContext) -> Any:
    assert isinstance(args, ComputePnLArgs)
    holdings = await ctx.portfolio_repo.list_holdings(owner=ctx.owner)
    quotes = await ctx.quote_provider.get_quotes([h.ticker for h in holdings])
    portfolio = compute_portfolio_pnl(holdings, quotes)
    ordered = sort_by_performance(portfolio, worst_first=args.worst_first)
    # Deterministic sort happens in code; the model only asked for it.
    return {
        "total_cost_basis": str(portfolio.total_cost_basis),
        "total_market_value": str(portfolio.total_market_value),
        "total_unrealized_pnl": str(portfolio.total_unrealized_pnl),
        "total_unrealized_pnl_pct": str(portfolio.total_unrealized_pnl_pct),
        "positions": [p.model_dump(mode="json") for p in ordered],
    }


async def _get_watchlist(args: BaseModel, ctx: ToolContext) -> Any:
    assert isinstance(args, GetWatchlistArgs)
    watchlist = await ctx.watchlist_repo.get_watchlist(args.name, owner=ctx.owner)
    if watchlist is None:
        return {"found": False, "name": args.name}
    return {"found": True, **watchlist.model_dump(mode="json")}


async def _place_order(args: BaseModel, ctx: ToolContext) -> Any:
    """The HITL demo tool (ADR-008 §4): NEVER executes — always routes to human approval.

    The args were already schema-validated by the registry; OrderDraft re-validates as the
    deterministic gate before anything is even queued. The returned status marker is what
    the research agent's harness detects to move the run to ESCALATED.
    """
    assert isinstance(args, PlaceOrderArgs)
    draft = OrderDraft(ticker=args.ticker.upper(), side=args.side, quantity=args.quantity)
    approval = default_approval_queue.submit(draft)
    return {
        "status": "requires_approval",
        "approval_id": approval.approval_id,
        "message": "Order queued for human approval — it will not execute until approved.",
    }


# --- Registry builder ----------------------------------------------------------------


def build_default_registry() -> ToolRegistry:
    """Register the four F2 tools with their scopes."""
    registry = ToolRegistry()
    registry.register(
        Tool(
            name="get_holdings",
            description="List the user's current portfolio holdings (ticker, qty, buy price).",
            scope=ToolScope.PORTFOLIO_READ,
            args_model=NoArgs,
            handler=_get_holdings,
            returns="list[{ticker: str, quantity: str, buy_price: str, buy_date: str, id: int}]",
        )
    )
    registry.register(
        Tool(
            name="get_quotes",
            description="Get latest delayed market prices for one or more NSE tickers.",
            scope=ToolScope.MARKET_READ,
            args_model=GetQuotesArgs,
            handler=_get_quotes,
            returns=(
                "dict[ticker, {ticker: str, price: str, as_of: str, currency: str, "
                "is_delayed: bool}]"
            ),
        )
    )
    registry.register(
        Tool(
            name="compute_pnl",
            description=(
                "Compute the portfolio's realized/unrealized P&L. Numbers are computed "
                "deterministically; optionally order positions worst-first."
            ),
            scope=ToolScope.PORTFOLIO_READ,
            args_model=ComputePnLArgs,
            handler=_compute_pnl,
            returns=(
                "{total_cost_basis: str, total_market_value: str, total_unrealized_pnl: str, "
                "total_unrealized_pnl_pct: str, positions: list[{ticker: str, quantity: str, "
                "cost_basis: str, market_value: str, unrealized_pnl: str, "
                "unrealized_pnl_pct: str, ...}]}"
            ),
        )
    )
    registry.register(
        Tool(
            name="get_watchlist",
            description="Get the tickers on one of the user's watchlists.",
            scope=ToolScope.PORTFOLIO_READ,
            args_model=GetWatchlistArgs,
            handler=_get_watchlist,
            returns="{found: bool, name: str, tickers: list[str]}",
        )
    )
    registry.register(
        Tool(
            name="place_order",
            description=(
                "Request a (mock) buy/sell order. The order is NEVER executed directly — it "
                "is queued for human approval (human-in-the-loop)."
            ),
            # portfolio:write is NOT in CHAT_ALLOWED_SCOPES: the chat assistant literally
            # cannot reach this tool (ADR-004 least privilege); only an agent explicitly
            # granted the write scope can even see it — and then it still only queues.
            scope=ToolScope.PORTFOLIO_WRITE,
            args_model=PlaceOrderArgs,
            handler=_place_order,
            returns="{status: 'requires_approval', approval_id: str, message: str}",
        )
    )
    return registry


# The scopes the chat assistant is permitted to use — read-only (ADR-004 least privilege).
CHAT_ALLOWED_SCOPES: set[ToolScope] = {ToolScope.PORTFOLIO_READ, ToolScope.MARKET_READ}
