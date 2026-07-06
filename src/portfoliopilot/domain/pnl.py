"""Deterministic profit & loss calculation — the heart of Tier-1.

CONCEPT: deterministic-first design (see docs/concepts/deterministic-pnl.md)

This module is the concrete embodiment of hard rule #1 (ADR-002, ADR-008 §6):
**the LLM never computes numbers.** Every rupee of P&L the assistant ever reports comes
from these pure functions, not from a language model. Given the same inputs they always
return the same output — testable, auditable, and impossible to hallucinate.

Design choices:
  * **Pure functions, no I/O.** Inputs are domain models; outputs are domain models.
    The caller (a tool/service) fetches holdings and quotes; this module only does math.
  * **Exact Decimal throughout; rounding is a *presentation* concern.** We keep monetary
    results unrounded so the invariant `unrealized_pnl == market_value - cost_basis`
    holds exactly (the property tests rely on it). Only the percentage — inherently a
    ratio — is rounded, to 2 dp. Formatting to paise for display happens at the edge.

Scope note: Phase 1 holdings are buy-only, so this computes **unrealized** P&L (mark to
market). Realized P&L requires sell transactions — a documented future extension.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal

from portfoliopilot.domain.models import (
    Holding,
    PortfolioPnL,
    PositionPnL,
    Quote,
)

_TWO_PLACES = Decimal("0.01")


def _pct(part: Decimal, whole: Decimal) -> Decimal:
    """Return part/whole as a percentage rounded to 2 dp. `whole` is always > 0 here."""
    return (part / whole * Decimal(100)).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_position_pnl(holding: Holding, quote: Quote) -> PositionPnL:
    """Unrealized P&L for one holding marked to `quote`.

    cost_basis  = quantity x buy_price      (what you paid)
    market_value = quantity x quote.price    (what it's worth now)
    unrealized  = market_value - cost_basis  (paper profit/loss)
    """
    cost_basis = holding.cost_basis
    market_value = holding.quantity * quote.price
    unrealized = market_value - cost_basis
    return PositionPnL(
        ticker=holding.ticker,
        quantity=holding.quantity,
        cost_basis=cost_basis,
        market_value=market_value,
        unrealized_pnl=unrealized,
        # cost_basis > 0 (quantity > 0 and buy_price > 0), so this never divides by zero.
        unrealized_pnl_pct=_pct(unrealized, cost_basis),
    )


def compute_portfolio_pnl(
    holdings: Iterable[Holding],
    quotes: Mapping[str, Quote],
) -> PortfolioPnL:
    """Aggregate unrealized P&L across holdings that have a quote.

    Holdings without a corresponding quote are **skipped** (not fabricated): we can't
    mark to market without a price, and inventing one would corrupt the totals. The
    caller decides how to surface "unpriced" holdings to the user. WHY skip rather than
    raise: a single missing quote shouldn't fail the whole portfolio view.

    Totals are computed from exact values, so
    `total_unrealized_pnl == total_market_value - total_cost_basis` holds exactly.
    """
    positions: list[PositionPnL] = []
    total_cost = Decimal(0)
    total_market = Decimal(0)

    for holding in holdings:
        quote = quotes.get(holding.ticker)
        if quote is None:
            continue
        pos = compute_position_pnl(holding, quote)
        positions.append(pos)
        total_cost += pos.cost_basis
        total_market += pos.market_value

    total_unrealized = total_market - total_cost
    # Guard the percentage against an empty/zero-cost portfolio (no priced holdings).
    total_pct = _pct(total_unrealized, total_cost) if total_cost > 0 else Decimal("0.00")

    return PortfolioPnL(
        positions=tuple(positions),
        total_cost_basis=total_cost,
        total_market_value=total_market,
        total_unrealized_pnl=total_unrealized,
        total_unrealized_pnl_pct=total_pct,
    )


def sort_by_performance(portfolio: PortfolioPnL, *, worst_first: bool = True) -> list[PositionPnL]:
    """Return positions sorted by unrealized P&L % — deterministic, not LLM-ordered.

    Backs queries like "show my P&L, worst performer first" (F2). The *sorting* is code;
    the LLM only decides that the user asked for a sort. WHY by percentage, not absolute
    rupees: percentage compares performance fairly across differently-sized positions.
    """
    return sorted(
        portfolio.positions,
        key=lambda p: p.unrealized_pnl_pct,
        reverse=not worst_first,
    )
