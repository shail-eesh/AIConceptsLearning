"""Tests for the SSE chat endpoint — full stack, offline (scripted LLM + fakes)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemorySessionStore,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.api.app import create_app
from portfoliopilot.api.dependencies import (
    get_llm_provider,
    get_portfolio_repository,
    get_quote_provider,
    get_session_store,
    get_watchlist_repository,
)
from portfoliopilot.domain.llm import LLMResponse, Message, Role, ToolCall, Usage
from portfoliopilot.domain.models import Holding


def _tool_call(call_id: str, name: str, args: dict) -> LLMResponse:
    return LLMResponse(
        message=Message(
            role=Role.ASSISTANT,
            tool_calls=(ToolCall(id=call_id, name=name, arguments=args),),
        ),
        model="fake/model",
        usage=Usage(cost_usd=Decimal("0.0001")),
    )


def _final(text: str) -> LLMResponse:
    return LLMResponse(
        message=Message(role=Role.ASSISTANT, content=text), model="fake/model", usage=Usage()
    )


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    portfolio = InMemoryPortfolioRepository()
    await portfolio.add_holding(
        Holding(
            ticker="TCS",
            quantity=Decimal("10"),
            buy_price=Decimal("3000"),
            buy_date=date(2024, 1, 1),
        ),
        owner="demo-user",
    )
    # Script: model calls compute_pnl, then answers.
    llm = FakeLLMProvider(
        [
            _tool_call("c1", "compute_pnl", {"worst_first": True}),
            _final("Your total P&L is +₹9,800."),
        ]
    )
    session_store = InMemorySessionStore()

    app.dependency_overrides[get_llm_provider] = lambda: llm
    app.dependency_overrides[get_portfolio_repository] = lambda: portfolio
    app.dependency_overrides[get_watchlist_repository] = InMemoryWatchlistRepository
    app.dependency_overrides[get_quote_provider] = FakeQuoteProvider
    app.dependency_overrides[get_session_store] = lambda: session_store

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        c.session_store = session_store  # type: ignore[attr-defined]  # for assertions
        yield c


async def test_chat_page_renders(client: AsyncClient) -> None:
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "PortfolioPilot" in resp.text
    assert "EventSource" in resp.text  # the SSE client is wired in


async def test_chat_stream_emits_tool_then_final(client: AsyncClient) -> None:
    resp = await client.get("/chat/stream", params={"session": "s1", "message": "What's my P&L?"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    body = resp.text
    # The reasoning stream shows the tool call, then the final answer, then done.
    assert "event: meta" in body
    assert "event: tool" in body
    assert "compute_pnl" in body
    assert "event: final" in body
    assert "+₹9,800" in body
    assert "event: done" in body


async def test_chat_persists_history_across_turn(client: AsyncClient) -> None:
    await client.get("/chat/stream", params={"session": "s2", "message": "hi"})
    store = client.session_store  # type: ignore[attr-defined]
    history = await store.get_history("s2")
    # User turn + assistant final are persisted (2 messages).
    assert [m.role for m in history] == [Role.USER, Role.ASSISTANT]
