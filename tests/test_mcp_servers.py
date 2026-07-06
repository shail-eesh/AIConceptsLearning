"""Tests for the MCP servers' tool logic (the impl functions, not the transport)."""

from __future__ import annotations

from mcp_servers.marketdata_mcp.server import corporate_actions_impl, get_quote_impl
from mcp_servers.news_mcp.server import latest_headlines_impl, search_news_impl


class TestNewsMCP:
    def test_search_news_returns_headlines(self) -> None:
        results = search_news_impl("reliance")
        assert results
        assert all(r["ticker"] == "RELIANCE" for r in results)
        assert "title" in results[0]

    def test_search_news_unknown_ticker(self) -> None:
        assert search_news_impl("NOSUCH") == []

    def test_latest_headlines_across_watchlist(self) -> None:
        results = latest_headlines_impl(["TCS", "INFY"])
        tickers = {r["ticker"] for r in results}
        assert tickers == {"TCS", "INFY"}


class TestMarketDataMCP:
    def test_get_quote_known(self) -> None:
        q = get_quote_impl("tcs")
        assert q["ticker"] == "TCS"
        assert q["price"] == "3980.00"
        assert q["delayed"] is True

    def test_get_quote_unknown(self) -> None:
        assert get_quote_impl("NOSUCH")["found"] is False

    def test_corporate_actions(self) -> None:
        actions = corporate_actions_impl("RELIANCE")
        assert any(a["type"] == "agm" for a in actions)
