"""Router agent — intent → cheapest capable path (F6, ADR-002).

CONCEPT: routing & model tiering (see docs/concepts/router-orchestrator.md)

A small/cheap model classifies each query into a `Route`; the orchestrator then dispatches to
the matching tier. This is "route by data shape, never RAG-everything" made executable: exact
facts → Tier-2, discussion → Tier-3, numbers → Tier-1 tools, news → MCP, multi-step →
the agent loop. Running the router on a *small* model is model tiering (ADR-003): the ~70% of
simple queries never touch the large model.
"""

from __future__ import annotations

import json
import re
from enum import StrEnum

from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.domain.llm import LLMProvider, Message, Role

_prompt_library = PromptLibrary()
_JSON_OBJ = re.compile(r"\{.*\}", re.DOTALL)


class Route(StrEnum):
    PORTFOLIO = "portfolio"  # Tier-1 deterministic tools
    KB_FACT = "kb_fact"  # Tier-2 knowledge base
    RAG = "rag"  # Tier-3 contextual RAG
    NEWS = "news"  # MCP news
    RESEARCH = "research"  # multi-step agent loop
    CHAT = "chat"  # fallback / general


# Fallback when the model's output can't be parsed — chat is the safe, cheap default.
_FALLBACK = Route.CHAT


async def classify_route(llm: LLMProvider, model: str, query: str) -> Route:
    """Classify `query` into a Route using a small model. Fails safe to CHAT."""
    system = _prompt_library.load("router")
    response = await llm.complete(
        [Message(role=Role.SYSTEM, content=system.text), Message.user(query)],
        model=model,
        max_tokens=30,
    )
    match = _JSON_OBJ.search(response.message.content or "")
    if not match:
        return _FALLBACK
    try:
        route = json.loads(match.group(0))["route"]
        return Route(route)
    except (json.JSONDecodeError, KeyError, ValueError):
        return _FALLBACK
