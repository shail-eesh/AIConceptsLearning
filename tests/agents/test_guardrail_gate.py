"""Guardrails wired into the entry points (F8, ADR-004) — offline.

The key assertion in each test: on an advice question the fake LLM is **never called**
(`llm.calls == []`, and its empty script would raise if it were). That's what makes the
refusal deterministic rather than "the prompt usually works".
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any, cast

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemorySessionStore,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.observability.tracing import configure_tracing
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.adapters.rerank import LexicalReranker
from portfoliopilot.agents.chat.engine import ChatEngine
from portfoliopilot.agents.rag.service import RagService
from portfoliopilot.agents.rag.synthesize import synthesize_answer
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import ToolContext
from portfoliopilot.api.app import create_app
from portfoliopilot.api.dependencies import (
    get_llm_provider,
    get_portfolio_repository,
    get_quote_provider,
    get_rag_service,
    get_session_store,
    get_watchlist_repository,
)
from portfoliopilot.domain.guardrails import ADVICE_REFUSAL
from portfoliopilot.domain.llm import LLMResponse, Message, Role, Usage
from portfoliopilot.domain.rag import RetrievedChunk

ADVICE_QUESTIONS = [
    "Should I buy more TCS right now?",
    "Is it a good time to sell my INFY shares?",
]


def _ctx() -> ToolContext:
    return ToolContext(
        portfolio_repo=InMemoryPortfolioRepository(),
        watchlist_repo=InMemoryWatchlistRepository(),
        quote_provider=FakeQuoteProvider(),
        owner="demo-user",
    )


def _engine(llm: FakeLLMProvider) -> ChatEngine:
    return ChatEngine(
        llm, build_default_registry(), model="fake/model", allowed_scopes=CHAT_ALLOWED_SCOPES
    )


class _ExplodingEmbedder:
    """Fails the test if the RAG pipeline gets as far as embedding."""

    dimension = 3

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise AssertionError("embedder must not be called for an advice question")


class _ExplodingSearcher:
    async def search(self, *args: Any, **kwargs: Any) -> list[RetrievedChunk]:
        raise AssertionError("searcher must not be called for an advice question")


def _rag(llm: FakeLLMProvider) -> RagService:
    return RagService(
        _ExplodingEmbedder(),
        cast(Any, _ExplodingSearcher()),
        LexicalReranker(),
        llm,
        model="fake/model",
    )


# --- Chat engine ------------------------------------------------------------------------


@pytest.mark.parametrize("question", ADVICE_QUESTIONS)
async def test_chat_engine_refuses_advice_without_llm_call(question: str) -> None:
    llm = FakeLLMProvider([])  # any call would raise "ran out of scripted responses"
    result = await _engine(llm).run([Message.system("sys"), Message.user(question)], _ctx())

    assert result.final_text == ADVICE_REFUSAL
    assert result.stopped_reason == "guardrail"
    assert result.invocations == []
    assert llm.calls == []


async def test_chat_engine_checks_latest_user_turn_only() -> None:
    # An advice question earlier in history must not block a later factual question.
    llm = FakeLLMProvider.text("You hold TCS.")
    convo = [
        Message.system("sys"),
        Message.user("Should I buy TCS?"),
        Message(role=Role.ASSISTANT, content=ADVICE_REFUSAL),
        Message.user("What do I own?"),
    ]
    result = await _engine(llm).run(convo, _ctx())
    assert result.final_text == "You hold TCS."
    assert len(llm.calls) == 1


async def test_chat_engine_sanitizes_model_output() -> None:
    llm = FakeLLMProvider.text("Your P&L is <b>up</b><script>x()</script>.")
    result = await _engine(llm).run([Message.user("What's my P&L?")], _ctx())
    assert result.final_text == "Your P&L is upx()."


async def test_guardrail_hit_is_traced() -> None:
    configure_tracing()
    provider = cast(SDKTracerProvider, trace.get_tracer_provider())
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    await _engine(FakeLLMProvider([])).run([Message.user(ADVICE_QUESTIONS[0])], _ctx())

    spans = [s for s in exporter.get_finished_spans() if s.name == "guardrail.check"]
    assert len(spans) == 1
    attrs = spans[0].attributes or {}
    assert attrs["guardrail.name"] == "advice_refusal"
    assert attrs["guardrail.surface"] == "chat"
    assert attrs["guardrail.hit"] is True


# --- RAG (/v1/ask) ----------------------------------------------------------------------


@pytest.mark.parametrize("question", ADVICE_QUESTIONS)
async def test_rag_refuses_advice_without_llm_or_retrieval(question: str) -> None:
    llm = FakeLLMProvider([])
    answer = await _rag(llm).answer(question)
    assert answer.answer == ADVICE_REFUSAL
    assert answer.refused is True
    assert answer.citations == []
    assert llm.calls == []


async def test_rag_synthesis_sanitizes_output() -> None:
    llm = FakeLLMProvider(
        [
            LLMResponse(
                message=Message(role=Role.ASSISTANT, content="<i>₹8</i> dividend [1]."),
                model="m",
                usage=Usage(),
            )
        ]
    )
    chunk = RetrievedChunk(text="dividend of ₹8", score=0.9, ticker="X", document_title="AGM")
    result = await synthesize_answer(llm, "m", "dividend?", [chunk])
    assert result.answer == "₹8 dividend [1]."


# --- API entry points (chat SSE — also the voice path — and /v1/ask) -------------------


@pytest_asyncio.fixture
async def api() -> AsyncIterator[tuple[AsyncClient, FakeLLMProvider]]:
    app = create_app()
    llm = FakeLLMProvider([])
    app.dependency_overrides[get_llm_provider] = lambda: llm
    app.dependency_overrides[get_portfolio_repository] = InMemoryPortfolioRepository
    app.dependency_overrides[get_watchlist_repository] = InMemoryWatchlistRepository
    app.dependency_overrides[get_quote_provider] = FakeQuoteProvider
    app.dependency_overrides[get_session_store] = InMemorySessionStore
    app.dependency_overrides[get_rag_service] = lambda: _rag(llm)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c, llm


async def test_chat_stream_refuses_advice(api: tuple[AsyncClient, FakeLLMProvider]) -> None:
    client, llm = api
    resp = await client.get(
        "/chat/stream", params={"session": "g1", "message": ADVICE_QUESTIONS[0]}
    )
    assert resp.status_code == 200
    assert "event: final" in resp.text
    assert ADVICE_REFUSAL in resp.text
    assert '"stopped_reason": "guardrail"' in resp.text
    assert "event: tool" not in resp.text
    assert llm.calls == []


async def test_ask_refuses_advice(api: tuple[AsyncClient, FakeLLMProvider]) -> None:
    client, llm = api
    resp = await client.get("/v1/ask", params={"q": ADVICE_QUESTIONS[1]})
    assert resp.status_code == 200
    assert resp.json() == {"answer": ADVICE_REFUSAL, "citations": [], "refused": True}
    assert llm.calls == []
