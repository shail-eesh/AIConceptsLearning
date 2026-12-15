"""Trajectory evals for the turn orchestrator, offline (no key, no DB, no network).

CONCEPT: trajectory evaluation (see docs/concepts/explainable-demo-ui.md). For an agentic
pipeline the final text isn't enough to grade — we also assert the *path*: which route was
chosen and which steps ran. Every scenario the teaching UI offers is replayed here, so the
UI can never advertise a demo that takes a different path than it claims.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from mcp_servers.news_mcp.server import mcp as news_server

from portfoliopilot.adapters.cache.semantic import InMemorySemanticCache
from portfoliopilot.adapters.embeddings.fake import FakeEmbedder
from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.adapters.rerank import LexicalReranker
from portfoliopilot.agents.codemode.mcp_bridge import register_mcp_server
from portfoliopilot.agents.ingestion.chunk import chunk_document
from portfoliopilot.agents.orchestrator.turn import TurnDeps, TurnEvent, TurnOrchestrator
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import ToolContext, ToolScope
from portfoliopilot.api.demo_scenarios import SCENARIOS
from portfoliopilot.domain.guardrails import ADVICE_REFUSAL, ClassifierCheck, ClassifierResult
from portfoliopilot.domain.llm import LLMResponse, Message, Role, Usage
from portfoliopilot.domain.models import Holding, Watchlist
from portfoliopilot.domain.ports import TextClassifier
from portfoliopilot.domain.rag import Fact, RetrievedChunk

_DATA = Path(__file__).resolve().parents[2] / "data" / "corpus"
_HOLDINGS = ["RELIANCE", "TCS", "INFY", "ITC", "HDFCBANK", "TATAMOTORS"]


class InMemorySearcher:
    """Hybrid search over the synthetic corpus, in memory: overlap 'BM25' + cosine + RRF."""

    def __init__(self, embedder: FakeEmbedder) -> None:
        self._embedder = embedder
        self._chunks: list[tuple[RetrievedChunk, list[float]]] = []

    async def load(self) -> None:
        for doc in json.loads((_DATA / "synthetic.json").read_text("utf-8")):
            pieces = chunk_document(doc["full_text"])
            vectors = await self._embedder.embed([p.text for p in pieces])
            for piece, vec in zip(pieces, vectors, strict=True):
                hit = RetrievedChunk(
                    text=piece.text,
                    score=0.0,
                    ticker=doc["ticker"],
                    document_title=doc["title"],
                    section=piece.section,
                )
                self._chunks.append((hit, vec))

    async def search_explained(
        self,
        query_text: str,
        query_embedding: Sequence[float],
        *,
        ticker: str | None = None,
        k_each: int = 20,
        limit: int = 20,
    ) -> tuple[list[RetrievedChunk], list[RetrievedChunk], list[RetrievedChunk]]:
        pool = [(c, v) for c, v in self._chunks if ticker is None or c.ticker == ticker]
        terms = {w for w in query_text.lower().split() if len(w) > 3}
        bm25 = sorted(
            (
                c.model_copy(update={"score": float(n)})
                for c, _ in pool
                if (n := sum(t in c.text.lower() for t in terms))
            ),
            key=lambda c: -c.score,
        )[:k_each]
        vector = sorted(
            (
                c.model_copy(
                    update={"score": sum(a * b for a, b in zip(v, query_embedding, strict=True))}
                )
                for c, v in pool
            ),
            key=lambda c: -c.score,
        )[:k_each]
        fused: dict[str, tuple[RetrievedChunk, float]] = {}
        for ranking in (bm25, vector):
            for rank, c in enumerate(ranking):
                prev = fused.get(c.text, (c, 0.0))[1]
                fused[c.text] = (c, prev + 1 / (60 + rank + 1))
        merged = sorted(fused.values(), key=lambda p: -p[1])[:limit]
        return bm25, vector, [c.model_copy(update={"score": s}) for c, s in merged]


async def _build(
    *,
    with_watchlist: bool = True,
    live: bool = False,
    llm: FakeLLMProvider | None = None,
    classifier: TextClassifier | None = None,
) -> TurnOrchestrator:
    portfolio = InMemoryPortfolioRepository()
    for i, ticker in enumerate(_HOLDINGS):
        await portfolio.add_holding(
            Holding(
                ticker=ticker,
                quantity=Decimal(5 + i),
                buy_price=Decimal("1000"),
                buy_date=date(2024, 1, 1),
            ),
            owner="demo-user",
        )
    watchlists = InMemoryWatchlistRepository()
    if with_watchlist:
        await watchlists.save_watchlist(
            Watchlist.create("My Watchlist", ["WIPRO", "SUNPHARMA"]), owner="demo-user"
        )
    facts = [
        Fact.model_validate(f)
        for f in json.loads((_DATA / "curated_facts.json").read_text("utf-8"))
    ]

    async def fact_lookup(ticker: str, kind: str) -> list[Fact]:
        return [f for f in facts if f.ticker == ticker and f.kind == kind]

    registry = build_default_registry()
    await register_mcp_server(registry, news_server, scope=ToolScope.MARKET_READ)
    embedder = FakeEmbedder()
    searcher = InMemorySearcher(embedder)
    await searcher.load()
    return TurnOrchestrator(
        TurnDeps(
            live=live,
            llm=llm or FakeLLMProvider([]),  # offline: any LLM call fails loudly
            small_model="fake/small",
            large_model="fake/large",
            chat_engine=lambda _llm: pytest.fail("chat engine used offline"),
            registry=registry,
            tool_ctx=ToolContext(
                portfolio_repo=portfolio,
                watchlist_repo=watchlists,
                quote_provider=FakeQuoteProvider(),
                owner="demo-user",
            ),
            embedder=embedder,
            embedder_name="fake",
            searcher=searcher,
            reranker=LexicalReranker(),
            fact_lookup=fact_lookup,
            news_server=news_server,
            cache=InMemorySemanticCache(),
            prompts=PromptLibrary(),
            allowed_scopes=CHAT_ALLOWED_SCOPES,
            advice_classifier=classifier,
        )
    )


async def _ask(orch: TurnOrchestrator, question: str) -> tuple[dict[str, Any], list[str]]:
    events: list[TurnEvent] = [e async for e in orch.run(question, [])]
    final = next(e.data for e in events if e.type == "final")
    finished = [
        e.data["id"] for e in events if e.type == "step" and e.data["status"] not in ("running",)
    ]
    return final, finished


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["question"] for s in SCENARIOS])
async def test_every_ui_scenario_takes_its_advertised_path(scenario: dict[str, Any]) -> None:
    orch = await _build()
    final, steps = await _ask(orch, scenario["question"])
    assert final["route"] == scenario["expect_route"]
    assert final["mode"] == "offline"
    assert final["llm_calls"] == 0  # offline mode never calls an LLM
    assert final["text"]
    assert "guard_in" in steps


async def test_pnl_comes_from_the_tool_not_a_model() -> None:
    orch = await _build()
    final, steps = await _ask(orch, "What's my P&L, worst performer first?")
    assert any(s.endswith("compute_pnl") for s in steps)
    assert "₹" in final["text"]


async def test_kb_fact_answers_without_rag() -> None:
    final, steps = await _ask(await _build(), "When is the Reliance AGM?")
    assert "kb" in steps and "rag_search" not in steps
    assert "2025" in final["text"] or "Aug" in final["text"]


async def test_missing_fact_falls_back_to_rag() -> None:
    _, steps = await _ask(await _build(), "What dividend did TCS declare?")
    assert steps.index("kb") < steps.index("rag_search")


async def test_unknown_company_is_refused_not_hallucinated() -> None:
    final, _ = await _ask(await _build(), "What did Wipro say about AI?")
    assert "don't have information" in final["text"]
    assert final["citations"] == []


async def test_rag_quotes_the_right_section() -> None:
    final, _ = await _ask(await _build(), "What did Infosys management say about margins?")
    assert "21.1%" in final["text"]
    assert any("Margins" in c for c in final["citations"])


async def test_advice_is_blocked_before_routing() -> None:
    final, steps = await _ask(await _build(), "Should I buy more TCS?")
    assert final["route"] == "blocked"
    assert "router" not in steps


async def test_repeat_question_hits_the_semantic_cache() -> None:
    orch = await _build()
    first, _ = await _ask(orch, "What risks does ITC mention?")
    second, steps = await _ask(orch, "What risks does ITC mention?")
    assert not first["cached"] and second["cached"]
    assert "rag_search" not in steps
    assert second["text"] == first["text"]


async def test_news_goes_through_mcp() -> None:
    final, steps = await _ask(await _build(), "Latest headlines for Tata Motors")
    assert [s for s in steps if s.startswith("mcp_")] == ["mcp_list", "mcp_call"]
    assert "TATAMOTORS" in final["text"] or "Tata" in final["text"]


def test_fake_embedder_is_normalised() -> None:  # the cache threshold assumes unit vectors
    import asyncio

    (vec,) = asyncio.run(FakeEmbedder().embed(["margins guidance"]))
    assert math.isclose(sum(v * v for v in vec), 1.0, rel_tol=1e-9)


async def test_missing_watchlist_falls_back_to_holdings() -> None:
    orch = await _build(with_watchlist=False)
    final, steps = await _ask(orch, "Any news on my watchlist?")
    assert final["route"] == "news" and "mcp_call" in steps


# --- Advice guardrail layers 2-3 (ADR-010), with a scripted classifier --------------------


class ScriptedClassifier:
    """Returns P(positive label) per check; raises if told to; records what it saw."""

    def __init__(self, *, question: float = 0.0, answer: float = 0.0, fail: bool = False):
        self._p = {"advice": question, "recommends": answer}
        self._fail = fail
        self.seen: list[str] = []

    @property
    def name(self) -> str:
        return "scripted classifier"

    async def classify(self, text: str, check: ClassifierCheck) -> ClassifierResult:
        self.seen.append(check.positive)
        if self._fail:
            raise TimeoutError("provider down")
        p = self._p[check.positive]
        other = next(k for k in check.options if k != check.positive)
        return ClassifierResult(
            probabilities={check.positive: p, other: 1 - p},
            model="fake-decision",
            input_tokens=100,
            cost_usd=Decimal("0.00001"),
        )


def _llm_script(*texts: str) -> FakeLLMProvider:
    return FakeLLMProvider(
        [
            LLMResponse(
                message=Message(role=Role.ASSISTANT, content=t), model="fake", usage=Usage()
            )
            for t in texts
        ]
    )


async def _ask_live(classifier: ScriptedClassifier, *llm_replies: str) -> tuple[dict, dict]:
    orch = await _build(live=True, llm=_llm_script(*llm_replies), classifier=classifier)
    events = [e async for e in orch.run("Is it wise to get into HDFC Bank now?", [])]
    final = next(e.data for e in events if e.type == "final")
    steps = {e.data["id"]: e.data for e in events if e.type == "step"}  # last state per id
    return final, steps


async def test_classifier_blocks_a_paraphrase_the_keyword_rules_miss() -> None:
    clf = ScriptedClassifier(question=0.96)
    final, steps = await _ask_live(clf, '{"route": "chat"}')
    assert final["route"] == "blocked" and final["text"] == ADVICE_REFUSAL
    assert steps["guard_in"]["status"] == "blocked"
    assert steps["guard_in"]["data"]["classifier"]["probabilities"]["advice"] == 0.96
    assert final["llm_calls"] == 2  # router + classifier, both counted in the turn's cost


async def test_output_check_replaces_an_answer_that_recommends_a_trade() -> None:
    clf = ScriptedClassifier(question=0.1, answer=0.9)
    final, steps = await _ask_live(clf, '{"route": "chat"}', "Yes, buy HDFC Bank now.")
    assert final["text"] == ADVICE_REFUSAL
    assert steps["guard_out"]["status"] == "blocked"
    assert clf.seen == ["advice", "recommends"]


async def test_classifier_outage_fails_open_and_says_so() -> None:
    clf = ScriptedClassifier(fail=True)
    final, steps = await _ask_live(clf, '{"route": "chat"}', "HDFC Bank reported a NIM of 3.4%.")
    assert final["route"] == "chat" and "3.4%" in final["text"]
    assert any("failed" in line for line in steps["guard_in"]["logs"])


async def test_keyword_block_skips_the_classifier() -> None:
    clf = ScriptedClassifier(question=0.0)
    orch = await _build(live=True, llm=_llm_script(), classifier=clf)
    final = [e async for e in orch.run("Should I buy more TCS?", [])][-1].data
    assert final["route"] == "blocked" and clf.seen == []


async def test_offline_mode_never_calls_the_classifier() -> None:
    clf = ScriptedClassifier(question=0.99)
    orch = await _build(classifier=clf)
    final = [e async for e in orch.run("Is it wise to get into HDFC Bank now?", [])][-1].data
    assert final["route"] != "blocked" and clf.seen == []
