"""Deterministic intent parsing — the offline router and the Tier-2 fact-key extractor.

CONCEPT: routing & model tiering (see docs/concepts/router-orchestrator.md) and
explainable-demo (see docs/concepts/explainable-demo-ui.md)

Two jobs, both pure functions (no I/O, so they live in the domain):

1. `keyword_route(text)` — a rules-based router. In live mode a small LLM classifies the
   route; with no API key this keyword router takes its place so the rest of the pipeline
   (real tools, real database, real search) still runs. It is also a useful baseline: the
   interview question "why use an LLM to route at all?" is answered by comparing the two.
   Rules are brittle on paraphrases ("how am I doing?"), the LLM isn't — that's the trade.

2. `parse_fact_query(text)` — turn "TCS dividend record date" into the exact Tier-2 key
   (ticker, kind). Tier-2 is a *keyed lookup*, so no LLM is needed at query time: exact
   facts → exact keys → zero hallucination (ADR-002).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Route names match `agents.orchestrator.router.Route` values (kept as strings here so the
# pure domain does not import from the agents layer).
PORTFOLIO = "portfolio"
KB_FACT = "kb_fact"
RAG = "rag"
NEWS = "news"
RESEARCH = "research"
CHAT = "chat"

# Company names / tickers the demo knows about → NSE ticker. Synthetic-data spirit: curated.
_COMPANY_TICKERS: dict[str, str] = {
    "reliance": "RELIANCE",
    "ril": "RELIANCE",
    "tcs": "TCS",
    "tata consultancy": "TCS",
    "infosys": "INFY",
    "infy": "INFY",
    "hdfc bank": "HDFCBANK",
    "hdfcbank": "HDFCBANK",
    "hdfc": "HDFCBANK",
    "icici bank": "ICICIBANK",
    "icicibank": "ICICIBANK",
    "icici": "ICICIBANK",
    "sbi": "SBIN",
    "sbin": "SBIN",
    "state bank": "SBIN",
    "itc": "ITC",
    "l&t": "LT",
    "larsen": "LT",
    "airtel": "BHARTIARTL",
    "bharti": "BHARTIARTL",
    "bhartiartl": "BHARTIARTL",
    "hindustan unilever": "HINDUNILVR",
    "hul": "HINDUNILVR",
    "hindunilvr": "HINDUNILVR",
    "tata motors": "TATAMOTORS",
    "tatamotors": "TATAMOTORS",
    "adani": "ADANIENT",
    "adanient": "ADANIENT",
    "wipro": "WIPRO",
    "maruti": "MARUTI",
    "sun pharma": "SUNPHARMA",
    "sunpharma": "SUNPHARMA",
    "asian paints": "ASIANPAINT",
    "asianpaint": "ASIANPAINT",
}

# Fact kind ← phrases that ask for it. Order matters: the most specific phrase wins.
_FACT_KINDS: list[tuple[str, tuple[str, ...]]] = [
    ("record_date", ("record date", "book closure")),
    ("ex_date", ("ex-date", "ex date", "exdate")),
    ("agm_date", ("agm date", "when is", "when was", "agm on", "date of the agm")),
    ("dividend", ("dividend",)),
]

_RESEARCH = re.compile(
    r"\b(compare|combined?|together with|along with|cross[- ]check|and (the )?news|"
    r"research|investigate|overall picture)\b",
    re.IGNORECASE,
)
_NEWS = re.compile(r"\b(news|headlines?|announce\w*|latest on|what'?s happening)\b", re.IGNORECASE)
_PORTFOLIO = re.compile(
    r"\b(p\s*&\s*l|pnl|profit|loss|gain|holdings?|portfolio|my stocks|worth|price|quote|"
    r"watchlist|invested|performer|best|worst|returns?)\b",
    re.IGNORECASE,
)
_RAG = re.compile(
    r"\b(say|said|discuss\w*|mention\w*|guidance|margin|commentary|management|risk|"
    r"decided|resolution|approved|explain|why|about|outlook|demerger|strategy)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FactQuery:
    ticker: str
    kind: str


def find_tickers(text: str) -> list[str]:
    """Return the NSE tickers mentioned in `text` (by name or symbol), in order, deduped."""
    lowered = text.lower()
    taken: list[tuple[int, int, str]] = []  # (start, end, ticker) of accepted matches
    # Longest names first so "tata motors" wins over a shorter overlapping alias.
    for name in sorted(_COMPANY_TICKERS, key=len, reverse=True):
        for m in re.finditer(rf"(?<![a-z]){re.escape(name)}(?![a-z])", lowered):
            if not any(s <= m.start() < e or s < m.end() <= e for s, e, _ in taken):
                taken.append((m.start(), m.end(), _COMPANY_TICKERS[name]))
    return list(dict.fromkeys(t for _, _, t in sorted(taken)))


def strip_company_names(text: str) -> str:
    """Remove company names/tickers, leaving the topic words.

    Used after retrieval is already filtered to one company: every candidate is about that
    company, so its name carries no ranking signal and only favours the chunk that happens
    to contain the document title.
    """
    out = text
    for name in sorted(_COMPANY_TICKERS, key=len, reverse=True):
        out = re.sub(rf"(?<![a-z]){re.escape(name)}(?![a-z])", " ", out, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", out).strip()


def parse_fact_query(text: str) -> FactQuery | None:
    """Map a question to an exact Tier-2 key, or None if it isn't a keyed-fact question."""
    tickers = find_tickers(text)
    if not tickers:
        return None
    lowered = text.lower()
    for kind, phrases in _FACT_KINDS:
        if any(p in lowered for p in phrases):
            # "when is X's AGM" → agm_date even though "when is" is generic.
            if kind == "agm_date" and "agm" not in lowered:
                continue
            return FactQuery(ticker=tickers[0], kind=kind)
    if "agm" in lowered and ("when" in lowered or "date" in lowered):
        return FactQuery(ticker=tickers[0], kind="agm_date")
    return None


def keyword_route(text: str) -> str:
    """Rules-based router (offline stand-in for the small-LLM router).

    Precedence mirrors the cost ladder: an exact fact is cheapest, then deterministic
    tools, then news, then document search; multi-source questions go to the agent loop.
    """
    if _RESEARCH.search(text) and (_PORTFOLIO.search(text) or _NEWS.search(text)):
        return RESEARCH
    if parse_fact_query(text) is not None:
        return KB_FACT
    if _NEWS.search(text):
        return NEWS
    if _PORTFOLIO.search(text) and not find_tickers_in_docs_question(text):
        return PORTFOLIO
    if find_tickers(text) and _RAG.search(text):
        return RAG
    if _PORTFOLIO.search(text):
        return PORTFOLIO
    return CHAT


def find_tickers_in_docs_question(text: str) -> bool:
    """True when a question names a company AND asks about document content.

    "What did Infosys say about margins?" mentions 'margin' (portfolio-ish word 'returns'
    is absent) — this keeps such questions on the RAG path instead of the tools path.
    """
    return bool(find_tickers(text)) and bool(_RAG.search(text))
