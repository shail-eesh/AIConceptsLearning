"""Ticker disambiguation (F7) — spoken/ambiguous names → candidate NSE tickers.

CONCEPT: disambiguation UX (see docs/concepts/voice-pipeline.md)

Voice input is ambiguous: "Tata" could mean TATAMOTORS, TATASTEEL, TCS, or TATAPOWER. This is
deterministic domain logic (a curated alias map) — not an LLM guess — so the assistant asks a
crisp clarifying question ("Tata Motors or Tata Steel?") instead of guessing wrong. Pure and
testable; the voice UI calls it to decide whether to prompt.
"""

from __future__ import annotations

# Spoken/company name -> candidate NSE tickers. Curated (synthetic-data spirit); extend freely.
_ALIASES: dict[str, list[str]] = {
    "tata": ["TATAMOTORS", "TATASTEEL", "TCS", "TATAPOWER"],
    "tata motors": ["TATAMOTORS"],
    "tata steel": ["TATASTEEL"],
    "tcs": ["TCS"],
    "bajaj": ["BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV"],
    "mahindra": ["M&M"],
    "adani": ["ADANIENT", "ADANIPORTS", "ADANIGREEN"],
    "reliance": ["RELIANCE"],
    "infosys": ["INFY"],
    "hdfc": ["HDFCBANK", "HDFCLIFE"],
    "icici": ["ICICIBANK"],
    "sbi": ["SBIN"],
    "itc": ["ITC"],
    "wipro": ["WIPRO"],
    "maruti": ["MARUTI"],
}


def disambiguate(name: str) -> list[str]:
    """Return candidate tickers for a spoken/typed name.

    - Exact alias → its candidate list (1 item = unambiguous; >1 = ask the user).
    - Already looks like a ticker (uppercase, known form) → returned as-is.
    - Unknown → the uppercased token as a best-effort single candidate.
    """
    key = name.strip().lower()
    if key in _ALIASES:
        return list(_ALIASES[key])
    # If the caller passed something ticker-like, keep it.
    return [name.strip().upper()]


def needs_disambiguation(name: str) -> bool:
    """True if the name maps to more than one candidate ticker (ask the user)."""
    return len(disambiguate(name)) > 1
