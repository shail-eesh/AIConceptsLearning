"""Fact extraction → Tier-2 knowledge base.

CONCEPT: LLM-as-extractor + validation before mutation
(see docs/concepts/fact-extraction-kb.md)

The LLM reads a filing and proposes structured facts (JSON). We then apply **deterministic
validation** — allowed `kind`, parseable dates, well-formed shape — before creating any
`Fact` (hard rule #5: no LLM decision mutates state without a deterministic validation
layer). Invalid proposals are dropped, not trusted. This is the "LLM does judgment, code
does the gate" split: extraction is genuinely fuzzy (unstructured filing → structured fact),
but what enters the KB is validated code output.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.domain.llm import LLMProvider, Message, Role
from portfoliopilot.domain.rag import Document, Fact

logger = logging.getLogger("portfoliopilot.ingestion.facts")

_ALLOWED_KINDS = {
    "agm_date",
    "egm_date",
    "dividend",
    "ex_date",
    "record_date",
    "board_change",
    "company_master",
}
_prompt_library = PromptLibrary()
_JSON_ARRAY = re.compile(r"\[.*\]", re.DOTALL)


# The field each kind must carry to be useful as an exact-answer fact.
_REQUIRED = {
    "agm_date": "agm_date",
    "egm_date": "egm_date",
    "ex_date": "ex_date",
    "record_date": "record_date",
    "dividend": "dividend_per_share",
    "board_change": "action",
}
_DATE_FORMATS = ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%d/%m/%Y")
_RUPEES_PAISE = re.compile(
    r"^(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:rupees?|rs\.?|inr)?"
    r"(?:\s*(?:and\s*)?(\d{1,2})\s*paise)?$",
    re.IGNORECASE,
)


def _parse_date(value: object) -> date | None:
    """Parse the date formats filings use; None if it isn't a real date."""
    if not isinstance(value, str) or not value.strip():
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def parse_rupees(value: object) -> Decimal | None:
    """'16 rupees' / '7 rupees 50 paise' / '₹8' / 'Rs. 15.90' / 8 → Decimal (2 dp).

    Deterministic text → number conversion: the LLM only copied the words from the filing.
    """
    if isinstance(value, int | float) and not isinstance(value, bool):
        amount = Decimal(str(value))
    elif isinstance(value, str):
        match = _RUPEES_PAISE.match(value.strip().replace(",", ""))
        if not match:
            return None
        amount = Decimal(match.group(1))
        if match.group(2):
            amount += Decimal(match.group(2)) / 100
    else:
        return None
    return amount.quantize(Decimal("0.01")) if amount >= 0 else None


def validate_fact(raw: object, ticker: str, source: str) -> tuple[Fact | None, str]:
    """Deterministic gate (rule 5): return (fact, "") or (None, reason it was rejected).

    Normalises what it can — dates to ISO, rupee amounts to decimals — and rejects facts
    missing the one field that makes them answerable (e.g. a record_date with no date).
    """
    if not isinstance(raw, dict):
        return None, "not an object"
    kind = raw.get("kind")
    attributes = raw.get("attributes")
    if kind not in _ALLOWED_KINDS:
        return None, f"unknown kind {kind!r}"
    if not isinstance(attributes, dict):
        return None, "attributes missing"

    clean: dict[str, Any] = {}
    for key, value in attributes.items():
        if key.endswith("_date"):
            parsed = _parse_date(value)
            if parsed is None:
                if key == _REQUIRED.get(str(kind)):
                    return None, f"{key} is not a date: {value!r}"
                continue  # drop an optional unparseable date rather than store junk
            clean[key] = parsed.isoformat()
        elif key == "dividend_per_share":
            amount = parse_rupees(value)
            if amount is None:
                return None, f"dividend_per_share is not an amount: {value!r}"
            clean[key] = str(amount)
            clean.setdefault("currency", "INR")
        else:
            clean[key] = value

    required = _REQUIRED.get(str(kind))
    if required and required not in clean:
        return None, f"{kind} fact has no {required}"
    return (
        Fact(
            ticker=ticker.upper(),
            kind=str(kind),
            attributes=clean,
            effective_date=_parse_date(raw.get("effective_date")),
            source=source,
        ),
        "",
    )


async def extract_facts(llm: LLMProvider, model: str, document: Document) -> list[Fact]:
    """Ask the LLM for facts, validate them, return the ones that pass."""
    system = _prompt_library.load("extract_facts")
    user = f'<filing ticker="{document.ticker}">\n{document.full_text}\n</filing>'
    response = await llm.complete(
        [Message(role=Role.SYSTEM, content=system.text), Message.user(user)],
        model=model,
        max_tokens=800,
    )
    content = response.message.content or "[]"
    match = _JSON_ARRAY.search(content)  # tolerate stray prose around the array
    if not match:
        return []
    try:
        proposals = json.loads(match.group(0))
    except json.JSONDecodeError:
        logger.warning("fact extraction returned invalid JSON for %s", document.source)
        return []
    if not isinstance(proposals, list):
        return []

    facts: list[Fact] = []
    for raw in proposals:
        fact, reason = validate_fact(raw, document.ticker, document.source)
        if fact is None:
            logger.warning("rejected fact from %s: %s (%r)", document.source, reason, raw)
        else:
            facts.append(fact)
    return facts
