"""Market-data MCP server (F4).

Exposes `get_quote(ticker)` (delayed price) and `corporate_actions(ticker)` (AGM/dividend/
ex-date calendar) over MCP. Synthetic data for the demo; the documented upgrade wires quotes
to the same free delayed source the main app uses and corporate actions to the Tier-2 KB.

Run:  uv run python -m mcp_servers.marketdata_mcp.server
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

# Synthetic delayed prices + corporate-action calendar.
_PRICES: dict[str, str] = {"RELIANCE": "2890.50", "TCS": "3980.00", "INFY": "1620.25"}
_ACTIONS: dict[str, list[dict[str, Any]]] = {
    "RELIANCE": [
        {"type": "agm", "date": "2025-08-14"},
        {"type": "dividend", "date": "2025-08-20", "per_share": "8.00"},
    ],
    "TCS": [{"type": "ex_date", "date": "2025-05-30"}],
}


def get_quote_impl(ticker: str) -> dict[str, Any]:
    """Return a delayed quote for a ticker (synthetic)."""
    price = _PRICES.get(ticker.upper())
    if price is None:
        return {"ticker": ticker.upper(), "found": False}
    return {"ticker": ticker.upper(), "price": price, "currency": "INR", "delayed": True}


def corporate_actions_impl(ticker: str) -> list[dict[str, Any]]:
    """Return upcoming corporate actions for a ticker (synthetic)."""
    return [{"ticker": ticker.upper(), **a} for a in _ACTIONS.get(ticker.upper(), [])]


mcp = FastMCP("portfoliopilot-marketdata")


@mcp.tool()
def get_quote(ticker: str) -> dict[str, Any]:
    """Get the latest delayed price for an NSE ticker (e.g. 'RELIANCE'). INR, delayed."""
    return get_quote_impl(ticker)


@mcp.tool()
def corporate_actions(ticker: str) -> list[dict[str, Any]]:
    """Get upcoming corporate actions (AGM, dividend, ex-date) for an NSE ticker."""
    return corporate_actions_impl(ticker)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
