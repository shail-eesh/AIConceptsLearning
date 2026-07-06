"""Chat UI + Server-Sent Events streaming endpoint (F2).

CONCEPT: SSE streaming + conversation memory (see docs/concepts/sse-chat-ui.md)

`GET /` serves the chat page. `GET /chat/stream` runs one turn and streams the reasoning
as it happens: an SSE `tool` event per tool call (so the user sees "🔧 compute_pnl" appear
live — the seed of the Phase-4 reasoning-trace panel), then a `final` event with the answer.

Why SSE (not WebSocket): the data flows one way (server → browser), SSE is plain HTTP,
auto-reconnects, and needs no extra protocol — the right tool for streaming tokens/events.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from portfoliopilot.agents.chat.engine import ChatEngine
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.tools.registry import ToolContext
from portfoliopilot.api.dependencies import (
    enforce_rate_limit,
    get_chat_engine,
    get_prompt_library,
    get_session_store,
    get_tool_context,
)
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
    engine: ChatEngine = Depends(get_chat_engine),
    ctx: ToolContext = Depends(get_tool_context),
    store: SessionStore = Depends(get_session_store),
    prompts: PromptLibrary = Depends(get_prompt_library),
) -> StreamingResponse:
    system = prompts.load("chat_system")
    history = await store.get_history(session)
    user_msg = Message.user(message)
    # Stable prefix first (system prompt), then memory, then the new turn — see the
    # prompt-caching concept doc for why order matters.
    convo = [Message.system(system.text), *history, user_msg]

    async def event_stream() -> AsyncIterator[str]:
        # Tell the client which prompt version answered — mirrors trace stamping.
        yield _sse("meta", {"prompt": system.ref, "model": engine.model})
        final_text = ""
        async for event in engine.run_events(convo, ctx):
            yield _sse(event.type, event.data)
            if event.type == "final":
                final_text = event.data["text"]
        # Persist only the user turn + the assistant's final text (compact memory).
        await store.append(session, user_msg)
        await store.append(session, Message(role=Role.ASSISTANT, content=final_text))
        yield _sse("done", {})

    return StreamingResponse(event_stream(), media_type="text/event-stream")
