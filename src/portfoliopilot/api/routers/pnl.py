"""Portfolio P&L endpoint (/v1/pnl).

This is Tier-1 in action: the endpoint gathers holdings (repository) and prices
(quote provider), then hands them to the deterministic `compute_portfolio_pnl`. The
number is never touched by an LLM (hard rule #1). Later, the F2 chat tool `compute_pnl`
calls this exact same domain function — one source of truth for the math.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from portfoliopilot.api.dependencies import (
    get_current_owner,
    get_portfolio_repository,
    get_quote_provider,
)
from portfoliopilot.domain.models import PortfolioPnL
from portfoliopilot.domain.pnl import compute_portfolio_pnl
from portfoliopilot.domain.ports import PortfolioRepository, QuoteProvider

router = APIRouter(prefix="/v1/pnl", tags=["pnl"])


@router.get("", response_model=PortfolioPnL)
async def get_portfolio_pnl(
    repo: PortfolioRepository = Depends(get_portfolio_repository),
    quotes: QuoteProvider = Depends(get_quote_provider),
    owner: str = Depends(get_current_owner),
) -> PortfolioPnL:
    holdings = await repo.list_holdings(owner=owner)
    # One batched quote fetch for the whole portfolio (concurrent inside the adapter).
    quote_map = await quotes.get_quotes([h.ticker for h in holdings])
    return compute_portfolio_pnl(holdings, quote_map)
