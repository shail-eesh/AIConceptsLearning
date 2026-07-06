"""API request/response schemas (DTOs).

CONCEPT: API DTOs vs domain models (see docs/concepts/fastapi-di-versioning.md)

These are the *wire* contract. Keeping them separate from the domain models means the
public API can stay stable while the domain evolves, and we never accidentally expose an
internal field. Request DTOs reuse the domain's constrained types (`Ticker`, `Price`,
`Quantity`) so validation rules aren't duplicated — a client sending a bad ticker or a
negative price is rejected at the edge with a clear 422.

Responses reuse the domain models directly (they're already Pydantic and serialize
cleanly). Note: `Decimal` money serializes to a JSON **string**, not a float — precise
by construction, no binary rounding on the wire.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from portfoliopilot.domain.models import Price, Quantity, Ticker


class HoldingCreate(BaseModel):
    """Payload to create a holding (no `id` — the server assigns it)."""

    ticker: Ticker
    quantity: Quantity
    buy_price: Price
    buy_date: date


class WatchlistCreate(BaseModel):
    """Payload to create/replace a watchlist."""

    name: str
    tickers: list[str] = []
