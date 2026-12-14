"""Chat UI + Server-Sent Events streaming endpoint (F2).

CONCEPT: SSE streaming + conversation memory (see docs/concepts/sse-chat-ui.md)

`GET /` serves the teaching UI. `GET /chat/stream` runs one turn through the turn
orchestrator (guardrail → router → cache → tools/KB/RAG/MCP/agent → guardrail) and streams a
`step` event for every stage as it happens, so the UI can animate the flow diagram and show
readable logs, then a `final` event with the answer. `GET /v1/demo/catalog` tells the UI what
data exists and which scenarios to suggest.

Why SSE (not WebSocket): the data flows one way (server → browser), SSE is plain HTTP,
auto-reconnects, and needs no extra protocol — the right tool for streaming tokens/events.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from portfoliopilot.adapters.vectorstore.catalog import CorpusCatalog
from portfoliopilot.agents.orchestrator.trace import CONCEPTS, Node, TraceStep
from portfoliopilot.agents.orchestrator.turn import TOOL_SYSTEMS, TurnOrchestrator
from portfoliopilot.agents.tools.portfolio_tools import CHAT_ALLOWED_SCOPES
from portfoliopilot.agents.tools.registry import ToolContext, ToolRegistry, ToolScope
from portfoliopilot.api.demo_scenarios import FEATURES, SCENARIOS
from portfoliopilot.api.dependencies import (
    bump_cache_epoch,
    enforce_rate_limit,
    get_agent_registry,
    get_corpus_catalog,
    get_llm_live,
    get_session_store,
    get_tool_context,
    get_turn_orchestrator,
)
from portfoliopilot.config import get_settings
from portfoliopilot.domain.disambiguation import disambiguate, needs_disambiguation
from portfoliopilot.domain.llm import Message, Role
from portfoliopilot.domain.ports import SessionStore

router = APIRouter(tags=["chat"])


@router.get("/v1/disambiguate", tags=["voice"])
async def disambiguate_ticker(name: str) -> dict[str, object]:
    """Resolve a spoken/ambiguous company name to candidate NSE tickers (F7)."""
    return {
        "name": name,
        "candidates": disambiguate(name),
        "needs_disambiguation": needs_disambiguation(name),
    }


@router.post("/v1/demo/reset", tags=["demo"], dependencies=[Depends(enforce_rate_limit)])
async def reset_demo() -> dict[str, str]:
    """Re-seed the synthetic demo portfolio (the public 'reset demo data' button, F10)."""
    from portfoliopilot.adapters.db.seed import seed

    await seed()
    return {"status": "reset"}


_templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _sse(event: str, data: dict[str, Any]) -> str:
    """Format one Server-Sent Event frame.

    ensure_ascii=False keeps ₹ and company names literal in the stream (browsers parse
    UTF-8 SSE fine); the payload must contain no bare newlines, which JSON guarantees.
    """
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/", response_class=HTMLResponse)
async def chat_page(request: Request) -> HTMLResponse:
    return _templates.TemplateResponse(request, "chat.html")


@router.get("/chat/stream", dependencies=[Depends(enforce_rate_limit)])
async def chat_stream(
    session: str,
    message: str,
    orchestrator: TurnOrchestrator = Depends(get_turn_orchestrator),
    store: SessionStore = Depends(get_session_store),
) -> StreamingResponse:
    """Run one turn through the full pipeline and stream every step as it happens.

    Events: `meta` (mode), `step` (one per pipeline stage, start and finish), `tool` (kept
    for older clients), `final` (answer + route + usage), `done`.
    """
    history = await store.get_history(session)
    user_msg = Message.user(message)

    async def event_stream() -> AsyncIterator[str]:
        yield _sse("meta", {"mode": orchestrator.mode})
        final_text = ""
        async for event in orchestrator.run(message, history):
            yield _sse(event.type, event.data)
            if event.type == "final":
                final_text = event.data["text"]
        # Persist only the user turn + the assistant's final text (compact memory).
        await store.append(session, user_msg)
        await store.append(session, Message(role=Role.ASSISTANT, content=final_text))
        step = TraceStep(
            id="memory",
            node=Node.MEMORY,
            title="Save to conversation memory",
            system="Session store (in-memory; Redis in production)",
            concepts=["memory"],
        )
        step.log(
            f"Kept your question and the final answer ({len(history) + 2} messages in "
            "this conversation), so follow-ups have context."
        )
        yield _sse("step", step.finish().to_event())
        yield _sse("done", {})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/v1/demo/cache/clear", tags=["demo"])
async def clear_cache() -> dict[str, int]:
    """Invalidate the semantic cache by bumping its epoch (how real systems invalidate)."""
    return {"epoch": bump_cache_epoch()}


# --- Demo catalog: what data exists, what to try, what each concept means ---------------

_CONCEPTS_DIR = Path(__file__).resolve().parents[4] / "docs" / "concepts"


@router.get("/v1/demo/catalog", tags=["demo"])
async def demo_catalog(
    live: bool = Depends(get_llm_live),
    ctx: ToolContext = Depends(get_tool_context),
    registry: ToolRegistry = Depends(get_agent_registry),
    catalog: CorpusCatalog = Depends(get_corpus_catalog),
) -> dict[str, Any]:
    """Everything the teaching UI shows before the first question.

    The portfolio summary is computed by the same `compute_pnl` tool chat uses (one source
    of truth for numbers), and documents/facts come straight from the searched tables.
    """
    settings = get_settings()
    pnl = json.loads(
        await registry.invoke(
            "compute_pnl", {"worst_first": False}, ctx, allowed=CHAT_ALLOWED_SCOPES
        )
    )
    watchlist = json.loads(
        await registry.invoke("get_watchlist", {}, ctx, allowed=CHAT_ALLOWED_SCOPES)
    )
    return {
        "mode": "live" if live else "offline",
        "models": {"small": settings.llm_small_model, "large": settings.llm_large_model},
        "guardrail": (
            settings.advice_classifier if live and settings.advice_classifier != "none" else "none"
        ),
        "embedder": "fake (offline)" if settings.use_fake_embeddings else "gemini",
        "quotes": "fake (offline)" if settings.use_fake_quotes else "yfinance (delayed)",
        "portfolio": pnl,
        "watchlist": watchlist,
        "documents": await catalog.documents(),
        "facts": await catalog.facts(),
        "tools": [
            {
                "name": t.name,
                "description": t.description,
                "scope": t.scope.value,
                "system": TOOL_SYSTEMS.get(t.name, "Tool"),
                "chat_can_use": t.scope in CHAT_ALLOWED_SCOPES,
            }
            for t in registry.tools(set(ToolScope))
        ],
        "features": FEATURES,
        "scenarios": SCENARIOS,
        "concepts": {
            k: {"title": c.title, "doc": c.doc, "summary": c.summary} for k, c in CONCEPTS.items()
        },
    }


@router.get("/v1/demo/concepts/{doc}", tags=["demo"], response_class=PlainTextResponse)
async def concept_doc(doc: str) -> str:
    """Serve a concept doc's markdown so the UI can show it without leaving the page.

    Only files that exist in docs/concepts are served (no path traversal: the name is
    matched against the directory listing, never joined blindly).
    """
    available = {p.name: p for p in _CONCEPTS_DIR.glob("*.md")}
    if doc not in available:
        raise HTTPException(status_code=404, detail="Unknown concept doc")
    return available[doc].read_text("utf-8")
