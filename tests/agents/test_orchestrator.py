"""Tests for the router, guardrails, and semantic cache (offline)."""

from __future__ import annotations

from portfoliopilot.adapters.cache.semantic import InMemorySemanticCache
from portfoliopilot.adapters.embeddings.fake import FakeEmbedder
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.agents.orchestrator.router import Route, classify_route
from portfoliopilot.domain.guardrails import (
    ADVICE_REFUSAL,
    is_advice_request,
    sanitize_output,
)
from portfoliopilot.domain.llm import LLMResponse, Message, Role, Usage


def _route(route: str) -> FakeLLMProvider:
    return FakeLLMProvider(
        [
            LLMResponse(
                message=Message(role=Role.ASSISTANT, content=f'{{"route":"{route}"}}'),
                model="m",
                usage=Usage(),
            )
        ]
    )


class TestRouter:
    async def test_classifies_known_route(self) -> None:
        assert (
            await classify_route(_route("kb_fact"), "m", "when is Reliance AGM?") == Route.KB_FACT
        )

    async def test_all_routes_parse(self) -> None:
        for r in Route:
            assert await classify_route(_route(r.value), "m", "q") == r

    async def test_unparseable_falls_back_to_chat(self) -> None:
        llm = FakeLLMProvider(
            [
                LLMResponse(
                    message=Message(role=Role.ASSISTANT, content="uhh"), model="m", usage=Usage()
                )
            ]
        )
        assert await classify_route(llm, "m", "q") == Route.CHAT


class TestGuardrails:
    def test_detects_advice_requests(self) -> None:
        for q in [
            "Should I buy more TCS?",
            "Is it a good time to sell INFY?",
            "what should I invest in?",
            "buy or sell Reliance?",
        ]:
            assert is_advice_request(q), q

    def test_allows_factual_questions(self) -> None:
        for q in ["What's my P&L?", "When is Reliance's AGM?", "price of TCS"]:
            assert not is_advice_request(q), q

    def test_refusal_text_present(self) -> None:
        assert "can't provide investment advice" in ADVICE_REFUSAL

    def test_sanitize_strips_html(self) -> None:
        assert sanitize_output("hello <script>alert(1)</script> world") == "hello alert(1) world"


class TestSemanticCache:
    async def test_hit_on_similar_query(self) -> None:
        embedder = FakeEmbedder()
        cache = InMemorySemanticCache(threshold=0.9)
        (e1,) = await embedder.embed(["what is my total profit and loss"])
        cache.put(e1, "Your P&L is +₹66,045.", epoch=1)
        # A near-identical query (same words) embeds close -> cache hit.
        (e2,) = await embedder.embed(["what is my total profit and loss"])
        assert cache.get(e2, epoch=1) == "Your P&L is +₹66,045."

    async def test_miss_on_different_query(self) -> None:
        embedder = FakeEmbedder()
        cache = InMemorySemanticCache(threshold=0.9)
        (e1,) = await embedder.embed(["what is my profit and loss"])
        cache.put(e1, "answer", epoch=1)
        (e2,) = await embedder.embed(["tell me about Reliance dividend history filings"])
        assert cache.get(e2, epoch=1) is None

    async def test_epoch_bump_invalidates(self) -> None:
        embedder = FakeEmbedder()
        cache = InMemorySemanticCache(threshold=0.9)
        (e,) = await embedder.embed(["my p&l"])
        cache.put(e, "stale", epoch=1)
        # Data changed -> epoch bumped -> old entry is not served.
        assert cache.get(e, epoch=2) is None

    async def test_ttl_expiry(self) -> None:
        now = [0.0]
        embedder = FakeEmbedder()
        cache = InMemorySemanticCache(threshold=0.9, ttl_seconds=10, clock=lambda: now[0])
        (e,) = await embedder.embed(["my p&l"])
        cache.put(e, "answer", epoch=1)
        now[0] = 11.0  # past TTL
        assert cache.get(e, epoch=1) is None
