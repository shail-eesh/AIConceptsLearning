"""Materiality classifier — LLM-as-classifier at scale (ADR-008 §6).

CONCEPT: LLM-as-classifier (see docs/concepts/news-watcher-workflow.md)

The one place the news-watcher uses the LLM: classify a headline into a category + a material
flag (structured output). Everything else in the watcher is deterministic. A small/cheap model
does this — classification is exactly the kind of high-volume, low-stakes judgment where model
tiering pays off. The output is validated deterministically; an unparseable response degrades
to "routine / not material" (fail safe — don't spam alerts on a bad classification).
"""

from __future__ import annotations

import json
import re

from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.domain.llm import LLMProvider, Message, Role
from portfoliopilot.domain.news import Headline, Materiality, MaterialityCategory

_prompt_library = PromptLibrary()
_JSON_OBJ = re.compile(r"\{.*\}", re.DOTALL)
_FALLBACK = Materiality(category=MaterialityCategory.ROUTINE, is_material=False)


async def classify_materiality(llm: LLMProvider, model: str, headline: Headline) -> Materiality:
    """Classify one headline. Fails safe to routine/not-material on any parse issue."""
    system = _prompt_library.load("materiality")
    user = f'<headline ticker="{headline.ticker}">{headline.title}</headline>'
    response = await llm.complete(
        [Message(role=Role.SYSTEM, content=system.text), Message.user(user)],
        model=model,
        max_tokens=60,
    )
    match = _JSON_OBJ.search(response.message.content or "")
    if not match:
        return _FALLBACK
    try:
        data = json.loads(match.group(0))
        return Materiality(
            category=MaterialityCategory(data["category"]),
            is_material=bool(data["is_material"]),
        )
    except (json.JSONDecodeError, KeyError, ValueError):
        return _FALLBACK
