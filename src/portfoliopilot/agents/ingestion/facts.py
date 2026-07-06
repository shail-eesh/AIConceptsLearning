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
from datetime import date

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


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _validate(raw: object, ticker: str, source: str) -> Fact | None:
    """Deterministic gate: only well-formed proposals become Facts."""
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    attributes = raw.get("attributes")
    if kind not in _ALLOWED_KINDS or not isinstance(attributes, dict):
        return None
    return Fact(
        ticker=ticker.upper(),
        kind=str(kind),
        attributes=attributes,
        effective_date=_parse_date(raw.get("effective_date")),
        source=source,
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
        fact = _validate(raw, document.ticker, document.source)
        if fact is not None:
            facts.append(fact)
    return facts
