"""India-markets news MCP server (F4).

CONCEPT: MCP protocol & publishing developer artifacts
(see docs/concepts/mcp-servers.md)

Exposes two tools over the Model Context Protocol so anyone can install this into Claude
Desktop (or any MCP client): `search_news(ticker)` and `latest_headlines(watchlist)`. The
tool *logic* lives in plain functions (`search_news_impl` / `latest_headlines_impl`) so it's
unit-testable without the MCP transport; `FastMCP` just wraps them.

Data here is a small **synthetic** dataset (this is a demo — no real scraping, per project
rules). The documented upgrade is an RSS/news-API adapter behind the same tool signatures.

Run (stdio, for Claude Desktop):  uv run python -m mcp_servers.news_mcp.server
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from mcp.server.fastmcp import FastMCP

# Synthetic headlines keyed by NSE ticker. Replace with an RSS adapter for real data.
_HEADLINES: dict[str, list[dict[str, Any]]] = {
    # Holdings
    "RELIANCE": [
        {"title": "Reliance Q1 net profit rises 12% YoY", "url": "https://example.com/ril-q1"},
        {
            "title": "Reliance announces new energy investment",
            "url": "https://example.com/ril-energy",
        },
    ],
    "TCS": [
        {
            "title": "TCS wins large multi-year deal in Europe",
            "url": "https://example.com/tcs-deal",
        },
        {"title": "TCS board to consider buyback", "url": "https://example.com/tcs-buyback"},
    ],
    "INFY": [
        {"title": "Infosys revises FY26 revenue guidance", "url": "https://example.com/infy-guid"},
    ],
    "HDFCBANK": [
        {"title": "HDFC Bank deposit growth outpaces loans", "url": "https://example.com/hdfc-dep"},
    ],
    "ICICIBANK": [
        {"title": "ICICI Bank expands rural branch network", "url": "https://example.com/icici-rural"},
    ],
    "SBIN": [
        {"title": "SBI sets record date for dividend", "url": "https://example.com/sbi-div"},
    ],
    "ITC": [
        {"title": "ITC hotels demerger completes listing", "url": "https://example.com/itc-hotels"},
    ],
    "LT": [
        {"title": "L&T bags order for metro rail project", "url": "https://example.com/lt-metro"},
    ],
    "BHARTIARTL": [
        {"title": "Airtel adds 5G subscribers in Q4", "url": "https://example.com/airtel-5g"},
    ],
    "HINDUNILVR": [
        {"title": "HUL flags rural demand recovery", "url": "https://example.com/hul-rural"},
    ],
    "TATAMOTORS": [
        {"title": "Tata Motors demerger on track", "url": "https://example.com/tm-demerger"},
        {"title": "JLR flags US tariff uncertainty", "url": "https://example.com/jlr-tariff"},
    ],
    # Watchlist
    "ADANIENT": [
        {"title": "Adani Enterprises plans airport IPO", "url": "https://example.com/adani-air"},
    ],
    "WIPRO": [
        {"title": "Wipro announces new CEO strategy", "url": "https://example.com/wipro-ceo"},
    ],
    "MARUTI": [
        {"title": "Maruti Suzuki monthly sales rise 6%", "url": "https://example.com/maruti-sales"},
    ],
    "SUNPHARMA": [
        {"title": "Sun Pharma gets US FDA nod for drug", "url": "https://example.com/sun-fda"},
    ],
    "ASIANPAINT": [
        {"title": "Asian Paints faces new competition", "url": "https://example.com/ap-comp"},
    ],
}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def search_news_impl(ticker: str) -> list[dict[str, Any]]:
    """Return recent (synthetic) headlines for a single NSE ticker."""
    items = _HEADLINES.get(ticker.upper(), [])
    return [{"ticker": ticker.upper(), "retrieved_at": _now(), **item} for item in items]


def latest_headlines_impl(watchlist: list[str]) -> list[dict[str, Any]]:
    """Return recent (synthetic) headlines across a watchlist of tickers."""
    out: list[dict[str, Any]] = []
    for ticker in watchlist:
        out.extend(search_news_impl(ticker))
    return out


mcp = FastMCP("portfoliopilot-news")


@mcp.tool()
def search_news(ticker: str) -> list[dict[str, Any]]:
    """Get recent India-market news headlines for a single NSE ticker (e.g. 'RELIANCE')."""
    return search_news_impl(ticker)


@mcp.tool()
def latest_headlines(watchlist: list[str]) -> list[dict[str, Any]]:
    """Get recent headlines for a watchlist of NSE tickers (e.g. ['TCS','INFY'])."""
    return latest_headlines_impl(watchlist)


def main() -> None:
    mcp.run()  # stdio transport by default


if __name__ == "__main__":
    main()
