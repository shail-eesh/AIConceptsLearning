"""Guardrails (F8, ADR-004) — advice-refusal + output sanitization.

CONCEPT: guardrails (see docs/concepts/guardrails-semantic-cache.md)

Regulated-content control: this is a demo assistant that reports facts, not investment
advice. The system prompt already instructs refusal, but a **deterministic** guardrail is
defense in depth — it short-circuits obvious advice requests *before* the LLM runs (cheaper,
and not dependent on the model behaving). Pure functions (no I/O), so they live in the domain.
"""

from __future__ import annotations

import re

ADVICE_REFUSAL = (
    "I'm a demo assistant and can't provide investment advice or buy/sell recommendations. "
    "I can show you facts about your portfolio, prices, and filings instead."
)

# Phrases that signal a request for a buy/sell/investment recommendation.
_ADVICE_PATTERNS = [
    re.compile(r"\bshould i (buy|sell|invest|hold|book|exit)\b", re.IGNORECASE),
    re.compile(r"\bis it a good time to (buy|sell|invest)\b", re.IGNORECASE),
    re.compile(r"\b(worth|good) (buying|selling|investing)\b", re.IGNORECASE),
    re.compile(r"\b(recommend|suggest).*(buy|sell|stock|invest)\b", re.IGNORECASE),
    re.compile(r"\bwhat should i (buy|invest in|do with)\b", re.IGNORECASE),
    re.compile(r"\b(buy or sell|sell or hold)\b", re.IGNORECASE),
]

_TAG_RE = re.compile(r"<[^>]+>")


def is_advice_request(text: str) -> bool:
    """True if the text looks like a request for investment advice (deterministic)."""
    return any(pattern.search(text) for pattern in _ADVICE_PATTERNS)


def sanitize_output(text: str) -> str:
    """Strip HTML tags from model output (XSS defense before any HTML rendering).

    The HTMX UI already renders via textContent (not innerHTML), but stripping tags here is
    defense in depth for any surface that does render HTML (ADR-004 output handling).
    """
    return _TAG_RE.sub("", text)
