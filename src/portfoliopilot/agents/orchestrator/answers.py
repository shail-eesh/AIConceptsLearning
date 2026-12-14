"""Deterministic answer templates — what offline mode says instead of an LLM.

CONCEPT: explainable-demo (see docs/concepts/explainable-demo-ui.md)

In live mode the LLM *phrases* answers from tool results. With no API key, these templates
phrase them instead. They only **format** values the tools already computed (hard rule #1:
no arithmetic here — every number below arrives as a string from `domain/pnl.py`, the KB or
the quote provider). That keeps offline answers honest: they're less fluent, never wrong.

Also home to `offline_portfolio_plan`, the keyword stand-in for "the LLM decides which
tools to call", so learners can compare it with real tool calling in live mode.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any

from portfoliopilot.domain.intent import find_tickers
from portfoliopilot.domain.rag import Fact, RetrievedChunk

OFFLINE_NOTE = "(Offline mode: this answer was written by a template, not an LLM.)"


def offline_portfolio_plan(message: str) -> list[tuple[str, dict[str, Any]]]:
    """Choose tools by keywords — the offline stand-in for LLM tool selection."""
    text = message.lower()
    plan: list[tuple[str, dict[str, Any]]] = []
    if "watchlist" in text:
        plan.append(("get_watchlist", {"name": "My Watchlist"}))
    tickers = find_tickers(message)
    if tickers and re.search(r"\b(price|quote|trading|worth)\b", text):
        plan.append(("get_quotes", {"tickers": tickers}))
    if re.search(r"\bholdings?\b|\bwhat do i own\b|\bmy stocks\b", text):
        plan.append(("get_holdings", {}))
    if re.search(r"p\s*&\s*l|pnl|profit|loss|gain|perform|best|worst|returns?|portfolio", text):
        plan.append(("compute_pnl", {"worst_first": "best" not in text}))
    return plan or [("compute_pnl", {"worst_first": True})]


def _inr(value: str | Decimal) -> str:
    """Format an already-computed amount in Indian grouping (₹4,08,529.65).

    Presentation only: the digits are regrouped, never recalculated.
    """
    amount = Decimal(str(value))
    sign = "-" if amount < 0 else ""
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = [head[max(i - 2, 0) : i] for i in range(len(head), 0, -2)][::-1]
        whole = ",".join([*pairs, tail])
    return f"{sign}₹{whole}.{frac}"


def _pct(value: str | Decimal) -> str:
    amount = Decimal(str(value))
    return f"{'+' if amount >= 0 else ''}{amount}%"


def format_tool_results(results: dict[str, Any]) -> str:
    """Write a portfolio answer from the tools' JSON results."""
    parts: list[str] = []
    if "compute_pnl" in results:
        pnl = results["compute_pnl"]
        parts.append(
            f"Your portfolio is worth {_inr(pnl['total_market_value'])} against "
            f"{_inr(pnl['total_cost_basis'])} invested: an unrealized P&L of "
            f"{_inr(pnl['total_unrealized_pnl'])} ({_pct(pnl['total_unrealized_pnl_pct'])})."
        )
        rows = [
            f"  {p['ticker']:<11} {_pct(p['unrealized_pnl_pct']):>8}   {_inr(p['unrealized_pnl'])}"
            for p in pnl["positions"]
        ]
        order = "best first" if rows and _first_is_best(pnl["positions"]) else "worst first"
        parts.append(f"Positions ({order}):\n" + "\n".join(rows))
    if "get_quotes" in results:
        quotes = results["get_quotes"]
        lines = [
            f"  {t}: {_inr(q['price'])} (delayed, as of {q['as_of']})" for t, q in quotes.items()
        ]
        parts.append("Latest prices:\n" + "\n".join(lines))
    if "get_holdings" in results:
        holdings = results["get_holdings"]
        lines = [
            f"  {h['ticker']:<11} {h['quantity']} shares @ {_inr(h['buy_price'])}" for h in holdings
        ]
        parts.append(f"You hold {len(holdings)} stocks:\n" + "\n".join(lines))
    if "get_watchlist" in results:
        wl = results["get_watchlist"]
        parts.append(f"Your watchlist '{wl['name']}': {', '.join(wl['tickers'])}.")
    return "\n\n".join(parts) + f"\n\n{OFFLINE_NOTE}"


def _first_is_best(positions: list[dict[str, Any]]) -> bool:
    if len(positions) < 2:
        return False
    return Decimal(positions[0]["unrealized_pnl_pct"]) > Decimal(
        positions[-1]["unrealized_pnl_pct"]
    )


_KIND_LABEL = {
    "agm_date": "AGM date",
    "egm_date": "EGM date",
    "dividend": "dividend",
    "ex_date": "ex-dividend date",
    "record_date": "record date",
    "board_change": "board change",
    "company_master": "company details",
}


def format_fact(fact: Fact) -> str:
    """One exact fact, stated with its source — no model involved, so nothing to hallucinate."""
    label = _KIND_LABEL.get(fact.kind, fact.kind)
    details = ", ".join(
        f"{k.replace('_', ' ')}: {_fmt_value(v)}" for k, v in fact.attributes.items()
    )
    return f"{fact.ticker} {label} → {details}.\nSource: {fact.source}"


def _fmt_value(value: Any) -> str:
    if isinstance(value, str):
        try:
            return date.fromisoformat(value).strftime("%d %B %Y")
        except ValueError:
            return value
    return str(value)


_WORD = re.compile(r"[a-z0-9]+")
_STOP = {
    "what",
    "did",
    "does",
    "say",
    "said",
    "about",
    "the",
    "its",
    "is",
    "a",
    "of",
    "on",
    "in",
    "and",
    "to",
    "for",
    "mention",
    "how",
    "was",
    "were",
    "any",
}


def _words(text: str) -> set[str]:
    """Lowercase words with a crude plural fold ("margins" ~ "margin")."""
    return {w.removesuffix("s") for w in _WORD.findall(text.lower()) if w not in _STOP}


def _best_paragraphs(query: str, text: str, n: int = 2) -> str:
    """Pick the paragraphs of a chunk that share the most words with the question."""
    terms = _words(query)
    paragraphs = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 40]
    if not paragraphs:
        return text.strip()
    ranked = sorted(paragraphs, key=lambda p: -len(terms & _words(p)))
    keep = set(ranked[:n])
    return "\n\n".join(p for p in paragraphs if p in keep)  # original order


def format_extractive_rag(query: str, chunks: list[RetrievedChunk]) -> str:
    """Offline RAG answer: quote the best-matching paragraphs verbatim, with citations."""
    best = chunks[0]
    others = "".join(f"\n[{i + 2}] {c.citation}" for i, c in enumerate(chunks[1:3]))
    return (
        "The most relevant passage I found:\n\n"
        f"“{_best_paragraphs(query, best.text)}”\n\n[1] {best.citation}{others}\n\n"
        "(Offline mode: with an API key, an LLM reads these passages and writes a short cited "
        "answer instead of quoting them.)"
    )


def format_headlines(headlines: list[dict[str, Any]]) -> str:
    if not headlines:
        return "No recent headlines for those stocks."
    lines = [f"  • {h['ticker']}: {h['title']}" for h in headlines]
    return "Recent headlines (synthetic news feed):\n" + "\n".join(lines) + f"\n\n{OFFLINE_NOTE}"


def format_research(pnl: dict[str, Any], headlines: list[dict[str, Any]]) -> str:
    """Offline research answer: join P&L positions with news per ticker."""
    news: dict[str, list[str]] = {}
    for h in headlines:
        news.setdefault(h["ticker"], []).append(h["title"])
    lines = [
        f"  {p['ticker']:<11} {_pct(p['unrealized_pnl_pct']):>8}   "
        f"{'; '.join(news.get(p['ticker'], ['no recent news']))}"
        for p in pnl["positions"]
    ]
    return (
        "Each holding's P&L next to its latest news (worst first):\n"
        + "\n".join(lines)
        + "\n\n(Offline mode: a fixed two-step plan ran instead of an LLM agent planning its "
        "own steps.)"
    )


CHAT_HELP = (
    "I can answer questions about your synthetic portfolio, company filings and news. "
    "Pick a scenario on the left to see each AI technique in action, for example "
    "'What's my P&L?' (tool calling), 'What did Infosys say about margins?' (RAG) or "
    "'Any news on my watchlist?' (MCP)."
)
