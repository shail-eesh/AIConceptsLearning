"""Deterministic fake quote provider.

CONCEPT: deterministic testing of external data (see docs/concepts/quote-provider-port.md)

External market data is, by nature, non-deterministic and unavailable offline — a bad
foundation for tests. This fake returns fixed prices so P&L and chat tests are
repeatable to the paise, run with no network, and never flake. It also powers a
"demo offline" mode when the real API is down or rate-limited.

It's a *fake*, not a *mock*: a real working implementation of the `QuoteProvider` port
backed by an in-memory price table, so code under test runs identically against it and
the yfinance adapter.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from portfoliopilot.domain.models import Quote

# A stable price table covering the synthetic seed portfolio + watchlist, so an offline
# demo shows sensible (invented) P&L. Prices are made up — synthetic data only.
_DEFAULT_PRICES: dict[str, str] = {
    "RELIANCE": "2890.50",
    "TCS": "3980.00",
    "INFY": "1620.25",
    "HDFCBANK": "1685.75",
    "ICICIBANK": "1210.40",
    "SBIN": "845.60",
    "ITC": "465.10",
    "LT": "3610.00",
    "BHARTIARTL": "1520.80",
    "HINDUNILVR": "2295.00",
    "TATAMOTORS": "965.30",
    "M&M": "2870.00",
    "ADANIENT": "3150.00",
    "WIPRO": "545.20",
    "MARUTI": "12850.00",
    "SUNPHARMA": "1780.00",
    "ASIANPAINT": "2340.50",
}

# A fixed timestamp keeps quotes byte-identical across test runs.
_FIXED_AS_OF = datetime(2026, 7, 6, 9, 30, tzinfo=UTC)


class FakeQuoteProvider:
    """Returns preset, deterministic quotes. Implements `QuoteProvider`."""

    def __init__(self, prices: dict[str, Decimal] | None = None) -> None:
        # Normalize keys to uppercase to match Ticker semantics.
        if prices is None:
            self._prices = {t: Decimal(p) for t, p in _DEFAULT_PRICES.items()}
        else:
            self._prices = {t.upper(): v for t, v in prices.items()}

    async def get_quote(self, ticker: str) -> Quote | None:
        price = self._prices.get(ticker.upper())
        if price is None:
            return None
        return Quote(ticker=ticker, price=price, as_of=_FIXED_AS_OF, is_delayed=True)

    async def get_quotes(self, tickers: Sequence[str]) -> dict[str, Quote]:
        result: dict[str, Quote] = {}
        for t in tickers:
            quote = await self.get_quote(t)
            if quote is not None:
                result[quote.ticker] = quote
        return result
