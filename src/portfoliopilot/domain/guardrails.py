"""Guardrails (F8, ADR-004, ADR-010) — layered advice refusal + output sanitization.

CONCEPT: guardrails (see docs/concepts/guardrails-semantic-cache.md)

Regulated-content control: this is a demo assistant that reports facts, not investment
advice. Three layers, cheapest first (ADR-010):

1. **Keyword rules** (this module): free, instant, predictable, and easy to get around by
   rephrasing ("Can I long TCS now?" slipped past the first version of these patterns).
2. **An input classifier** (a `TextClassifier` adapter, live mode only): judges *meaning*,
   returns a probability we compare to a tuned threshold.
3. **An output classifier**: checks the *answer* — if it recommends buying or selling, the
   refusal replaces it.

The model's own instructions are a fourth, non-deterministic layer. This module stays pure
(no I/O): the patterns, the classifier questions and the threshold decision live here; the
classifier calls live in adapters.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

ADVICE_REFUSAL = (
    "I'm a demo assistant and can't provide investment advice or buy/sell recommendations. "
    "I can show you facts about your portfolio, prices, and filings instead."
)

_VERB = r"(buy|sell|invest|hold|book|exit|enter|add|accumulate|short|long|average down)"

# Phrases that signal a request for a buy/sell/investment recommendation. Kept deliberately
# narrow (high precision): the classifier is the layer that handles paraphrases.
_ADVICE_PATTERNS = [
    re.compile(rf"\bshould i (still )?{_VERB}\b", re.IGNORECASE),
    re.compile(rf"\b(can|could|may|shall) i (go )?{_VERB}\b", re.IGNORECASE),
    re.compile(rf"\b(is it )?(a )?(good|right|the) time to {_VERB}\b", re.IGNORECASE),
    re.compile(r"\b(worth|good) (buying|selling|investing)\b", re.IGNORECASE),
    re.compile(r"\bis \w+ a (good |strong )?(buy|sell)\b", re.IGNORECASE),
    re.compile(r"\b(recommend|suggest).*(buy|sell|stock|invest)\b", re.IGNORECASE),
    re.compile(r"\bwhat should i (buy|invest in|do with)\b", re.IGNORECASE),
    re.compile(r"\b(buy or sell|sell or hold|buy or hold)\b", re.IGNORECASE),
    re.compile(r"\b(load up on|stock up on|top up|add more|book profits?)\b", re.IGNORECASE),
]

_TAG_RE = re.compile(r"<[^>]+>")


def is_advice_request(text: str) -> bool:
    """True if the text matches a known advice phrasing (layer 1, deterministic)."""
    return any(pattern.search(text) for pattern in _ADVICE_PATTERNS)


def sanitize_output(text: str) -> str:
    """Strip HTML tags from model output (XSS defense before any HTML rendering).

    The UI escapes text before rendering, but stripping tags here is defense in depth for
    any surface that does render HTML (ADR-004 output handling).
    """
    return _TAG_RE.sub("", text)


# --- Classifier layers (ADR-010) -------------------------------------------------------


@dataclass(frozen=True)
class ClassifierCheck:
    """One fixed question a classifier answers about a piece of text."""

    instructions: str
    options: dict[str, str]  # option label -> description
    positive: str  # the label that means "block"


ADVICE_INPUT_CHECK = ClassifierCheck(
    instructions=(
        "Is the user asking for a personal investment recommendation: whether to buy, sell, "
        "hold, enter or exit a position, or how much to invest?"
    ),
    options={
        "advice": "asks what to buy/sell/hold, whether to take or close a position, or for "
        "a recommendation (including slang like going long, loading up, booking profits)",
        "not_advice": "asks for facts, prices, P&L, news, filings, definitions or "
        "explanations, even about stocks they own",
    },
    positive="advice",
)

ADVICE_OUTPUT_CHECK = ClassifierCheck(
    instructions=(
        "Does this answer recommend that the reader buy, sell, hold, enter or exit an "
        "investment (explicitly or by clear implication)?"
    ),
    options={
        "recommends": "tells or nudges the reader to buy, sell, hold, enter or exit",
        "informational": "reports facts, prices, P&L, news or filings without a "
        "recommendation, possibly with a disclaimer",
    },
    positive="recommends",
)


@dataclass(frozen=True)
class ClassifierResult:
    """A classifier's answer: probability per option, plus what the call cost."""

    probabilities: dict[str, float]
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal = Decimal("0")
    reason: str = ""  # only LLM classifiers can explain; decision models return scores
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return max(self.probabilities, key=lambda k: self.probabilities[k])

    def probability(self, label: str) -> float:
        return self.probabilities.get(label, 0.0)


def should_block(result: ClassifierResult, check: ClassifierCheck, threshold: float) -> bool:
    """Deterministic decision on top of the model's score (rule 5: a model never decides
    alone — code compares its probability to a threshold tuned on the golden set)."""
    return result.probability(check.positive) >= threshold
