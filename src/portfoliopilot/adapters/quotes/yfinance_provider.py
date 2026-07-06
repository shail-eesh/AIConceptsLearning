"""yfinance-backed quote provider (free, delayed prices).

CONCEPT: third-party isolation (see docs/concepts/quote-provider-port.md)

yfinance is the ONLY thing that knows about Yahoo Finance here — symbol suffixes,
sync API, network errors. The rest of the app sees only the `QuoteProvider` port and
domain `Quote`s. Swapping to another free data source is a new adapter, nothing else.

Two integration details worth knowing:
  * **NSE symbol suffix:** Yahoo lists Indian equities as `RELIANCE.NS` (NSE) /
    `.BO` (BSE). We map our bare ticker -> `<TICKER>.NS`. `_to_yahoo_symbol` is the seam
    if we ever need BSE or explicit exchange handling.
  * **Sync -> async:** yfinance is a blocking library. Calling it directly would stall
    the FastAPI event loop, so every call is offloaded with `asyncio.to_thread`. This
    keeps the port's async contract honest.

Per PRD non-goals this is delayed data only — `is_delayed=True` always.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

import yfinance as yf

from portfoliopilot.domain.models import Quote


def _to_yahoo_symbol(ticker: str) -> str:
    """Map a bare NSE ticker to Yahoo Finance's symbol format (e.g. RELIANCE -> RELIANCE.NS)."""
    return f"{ticker.upper()}.NS"


def _fetch_price_sync(symbol: str) -> Decimal | None:
    """Blocking price fetch for one symbol. Runs in a worker thread.

    Uses yfinance `fast_info` (a lightweight quote) and defends against the many ways a
    free API can disappoint: unknown symbol, missing field, transient error. On any
    failure we return None rather than raising — the caller treats a missing quote as
    'unavailable', which is exactly right for a best-effort delayed feed.
    """
    try:
        info = yf.Ticker(symbol).fast_info
        last = info.get("last_price") if hasattr(info, "get") else info.last_price
        if last is None:
            return None
        # Convert through str so we don't inherit float's binary artifacts into Decimal.
        return Decimal(str(last))
    except Exception:
        # WHY broad except: yfinance surfaces network/parse errors as many exception
        # types; for a best-effort quote 'no data' is the right outcome, not a crash.
        # (In Phase 3, agent tool-calls classify such errors per the ADR-008 taxonomy;
        # here at the adapter edge, None is the honest signal.)
        return None


class YFinanceQuoteProvider:
    """Delayed quotes from Yahoo Finance. Implements `QuoteProvider`."""

    async def get_quote(self, ticker: str) -> Quote | None:
        price = await asyncio.to_thread(_fetch_price_sync, _to_yahoo_symbol(ticker))
        if price is None:
            return None
        return Quote(
            ticker=ticker,
            price=price,
            as_of=datetime.now(UTC),
            is_delayed=True,
        )

    async def get_quotes(self, tickers: Sequence[str]) -> dict[str, Quote]:
        # Fetch concurrently: N blocking calls run in parallel worker threads, so a
        # 12-holding portfolio priced in ~max(call) instead of sum(calls).
        quotes = await asyncio.gather(*(self.get_quote(t) for t in tickers))
        return {q.ticker: q for q in quotes if q is not None}
