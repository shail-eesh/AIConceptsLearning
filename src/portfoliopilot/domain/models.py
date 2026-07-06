"""Core domain models for the portfolio.

CONCEPT: pydantic-domain-modeling (see docs/concepts/pydantic-domain-modeling.md)

These are the pure value objects at the heart of F1. They contain data + validation
rules only — no database, no HTTP, no LLM. Everything here is:

  * **Immutable** (`frozen=True`): a Quote or a Holding is a *value*, not a mutable
    record. Two Holdings with the same fields are equal and hashable. Immutability
    removes a whole class of "who mutated this?" bugs and makes the objects safe to
    cache and pass across the async boundaries we'll add later.
  * **Strict** (`extra="forbid"`): unknown fields raise, so a typo in an API payload
    or a drifted DB row is caught at the boundary, not silently swallowed.
  * **Decimal for money** (never float): see WHY on `Money` below.

WHY money is Decimal, not float
--------------------------------
`0.1 + 0.2 == 0.30000000000000004` in binary float. For P&L on real portfolios that
rounding is unacceptable — it compounds across thousands of shares and many holdings.
`decimal.Decimal` is base-10 and exact. This pairs with hard-rule #1 (ADR-002/008):
the LLM never computes numbers, and the deterministic code that *does* uses a numeric
type that can't silently lose paise.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

# --- Reusable, self-validating field types (value objects as annotated types) ---


def _clean_ticker(value: str) -> str:
    """Strip surrounding whitespace and uppercase, BEFORE the alphabet check runs.

    WHY a BeforeValidator (not StringConstraints' strip/to_upper flags): Pydantic
    checks the `pattern` against the *raw* input, before those flags transform it —
    so " reliance " would fail the uppercase-only pattern. Running normalization in a
    BeforeValidator guarantees the pattern sees the already-cleaned value.
    """
    return value.strip().upper() if isinstance(value, str) else value


# CONCEPT: value object. A Ticker isn't "just a string" — it has rules (uppercase,
# non-empty, a restricted alphabet). Encoding those rules once, in the type, means
# every model that uses `Ticker` gets the same validation for free.
# The alphabet allows Indian-market symbols like M&M, BAJAJ-AUTO, and BSE numeric codes.
Ticker = Annotated[
    str,
    BeforeValidator(_clean_ticker),
    StringConstraints(min_length=1, max_length=20, pattern=r"^[A-Z0-9&.\-]+$"),
]

# Money quantities. Positive-price / positive-quantity invariants live in the type so
# an invalid Holding cannot even be constructed. `Money` is non-negative (a market
# value or cost can be zero); prices and quantities must be strictly positive.
Money = Annotated[Decimal, Field(ge=0)]
Price = Annotated[Decimal, Field(gt=0)]
Quantity = Annotated[Decimal, Field(gt=0)]


class _Frozen(BaseModel):
    """Base for immutable, strict domain value objects.

    WHY a shared base: keeps the frozen/strict config in one place so every model
    below is consistent. `frozen=True` also makes instances hashable.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")


class Holding(_Frozen):
    """A single position: `quantity` shares of `ticker` bought at `buy_price`.

    This is a *lot* model (one buy). It is deliberately simple — the synthetic
    portfolio in Phase 1 is buy-only, which is all that's needed to demonstrate
    unrealized P&L. Realized P&L requires sell transactions; that's a documented
    scope boundary (see docs/concepts/deterministic-pnl.md, added in Step 4).
    """

    # `id` is assigned by the persistence layer; the domain model itself doesn't
    # require one, so it's optional. WHY: the domain shouldn't depend on the DB's
    # notion of identity — a Holding is valid before it's ever saved.
    id: int | None = None
    ticker: Ticker
    quantity: Quantity
    buy_price: Price
    buy_date: date

    @property
    def cost_basis(self) -> Decimal:
        """Total amount paid for this lot = quantity x buy_price.

        CONCEPT: deterministic-first design. This is arithmetic, so it's *code* — never
        something we'd ask an LLM to do (hard rule #1). It's a derived value, computed
        on demand, so it can never drift out of sync with its inputs.
        """
        return self.quantity * self.buy_price


class Quote(_Frozen):
    """A delayed market price for a ticker at a point in time.

    `is_delayed` is always True here by design: this is a demo system on free delayed
    data (PRD non-goal: no real-time feeds). Carrying the flag makes that explicit in
    every price the UI shows, rather than implying live data we don't have.
    """

    ticker: Ticker
    price: Money  # a quote can legitimately be 0 (e.g. a halted/suspended scrip)
    as_of: datetime
    currency: str = "INR"
    is_delayed: bool = True


class Watchlist(_Frozen):
    """A named, ordered, de-duplicated set of tickers the user is watching.

    Stored as a tuple (not a list) to keep the model immutable. Dedup + validation
    happen in `create()` so the invariant "no duplicates, all valid tickers" holds
    for every instance.
    """

    name: str = Field(min_length=1, max_length=100)
    tickers: tuple[Ticker, ...] = ()

    @classmethod
    def create(cls, name: str, tickers: list[str]) -> Watchlist:
        """Build a watchlist, removing duplicates while preserving first-seen order.

        WHY a factory instead of doing this in a validator: dedup is a small piece of
        deterministic domain logic; making it an explicit constructor documents the
        intent and keeps the raw model init predictable.
        """
        seen: dict[str, None] = {}
        for raw in tickers:
            # Normalize through the Ticker rules by round-tripping a tiny model, so
            # "reliance" and " RELIANCE " collapse to the same key.
            normalized = _normalize_ticker(raw)
            seen.setdefault(normalized, None)
        return cls(name=name, tickers=tuple(seen.keys()))


class PositionPnL(_Frozen):
    """Unrealized profit/loss for one holding at a given market price.

    Produced by the deterministic P&L service (Step 4), not constructed by hand in
    normal flow — but it's a domain value object, so it lives here with the other
    models. All fields are Decimal for the same money-precision reason as above.
    """

    ticker: Ticker
    quantity: Quantity
    cost_basis: Money
    market_value: Money
    unrealized_pnl: Decimal  # can be negative (a loss), so no ge/gt constraint
    unrealized_pnl_pct: Decimal


class PortfolioPnL(_Frozen):
    """Aggregate unrealized P&L across all positions in the portfolio."""

    positions: tuple[PositionPnL, ...]
    total_cost_basis: Money
    total_market_value: Money
    total_unrealized_pnl: Decimal
    total_unrealized_pnl_pct: Decimal


def _normalize_ticker(raw: str) -> str:
    """Apply the Ticker validation rules to a raw string and return the clean form.

    Small helper so `Watchlist.create` can normalize before de-duplicating. Uses a
    one-field model to reuse the exact `Ticker` constraints (single source of truth).
    """

    class _T(_Frozen):
        t: Ticker

    return _T(t=raw).t
