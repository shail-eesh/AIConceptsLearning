"""Offline intent parsing: the deterministic stand-in for the small-LLM router."""

from __future__ import annotations

import pytest

from portfoliopilot.domain.intent import (
    find_tickers,
    keyword_route,
    parse_fact_query,
    strip_company_names,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("price of TCS and Infosys", ["TCS", "INFY"]),
        ("What did HDFC Bank say?", ["HDFCBANK"]),
        ("Latest headlines for Tata Motors", ["TATAMOTORS"]),  # not TCS via "tata"
        ("how is the weather", []),
    ],
)
def test_find_tickers(text: str, expected: list[str]) -> None:
    assert find_tickers(text) == expected


@pytest.mark.parametrize(
    ("text", "route"),
    [
        ("What's my P&L?", "portfolio"),
        ("When is the Reliance AGM?", "kb_fact"),
        ("What did Infosys management say about margins?", "rag"),
        ("Any news on my watchlist?", "news"),
        ("Compare my P&L with the news on each holding", "research"),
        ("hello there", "chat"),
    ],
)
def test_keyword_route(text: str, route: str) -> None:
    assert keyword_route(text) == route


def test_fact_query_is_an_exact_key() -> None:
    q = parse_fact_query("When is the Reliance AGM?")
    assert q is not None and (q.ticker, q.kind) == ("RELIANCE", "agm_date")
    assert parse_fact_query("What did Infosys say about margins?") is None


def test_strip_company_names_keeps_topic_words() -> None:
    assert strip_company_names("What did HDFC Bank say about margin?") == (
        "What did say about margin?"
    )
