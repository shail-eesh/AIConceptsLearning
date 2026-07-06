"""Tests for the quote providers.

The fake is fully unit-tested (deterministic, no network). The yfinance adapter gets a
single network-guarded smoke test that self-skips offline — enough to catch "the API
shape changed" without making the suite depend on the internet.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.adapters.quotes.yfinance_provider import (
    YFinanceQuoteProvider,
    _to_yahoo_symbol,
)
from portfoliopilot.domain.ports import QuoteProvider


def _port_conformance() -> list[QuoteProvider]:
    # Static (mypy) proof both adapters satisfy the QuoteProvider port.
    return [FakeQuoteProvider(), YFinanceQuoteProvider()]


class TestFakeQuoteProvider:
    async def test_known_ticker_returns_deterministic_quote(self) -> None:
        provider = FakeQuoteProvider()
        q1 = await provider.get_quote("RELIANCE")
        q2 = await provider.get_quote("reliance")  # case-insensitive
        assert q1 is not None and q2 is not None
        assert q1.price == Decimal("2890.50")
        assert q1.as_of == q2.as_of  # fixed timestamp -> repeatable
        assert q1.is_delayed is True

    async def test_unknown_ticker_returns_none(self) -> None:
        assert await FakeQuoteProvider().get_quote("NOSUCH") is None

    async def test_custom_prices_override(self) -> None:
        provider = FakeQuoteProvider({"TCS": Decimal("9999.99")})
        q = await provider.get_quote("TCS")
        assert q is not None and q.price == Decimal("9999.99")
        # Only provided tickers exist in a custom table.
        assert await provider.get_quote("RELIANCE") is None

    async def test_batch_omits_missing(self) -> None:
        provider = FakeQuoteProvider()
        quotes = await provider.get_quotes(["RELIANCE", "NOSUCH", "TCS"])
        assert set(quotes) == {"RELIANCE", "TCS"}


class TestYFinanceProvider:
    def test_symbol_mapping(self) -> None:
        assert _to_yahoo_symbol("reliance") == "RELIANCE.NS"

    @pytest.mark.integration
    async def test_live_quote_smoke(self) -> None:
        # Network-dependent: skips if the API is unreachable/rate-limited.
        q = await YFinanceQuoteProvider().get_quote("RELIANCE")
        if q is None:
            pytest.skip("yfinance returned no data (offline or rate-limited)")
        assert q.price > 0
        assert q.is_delayed is True
