"""Turn orchestrator — one chat message through the whole AI pipeline, step by step.

CONCEPT: orchestration + explainability (see docs/concepts/explainable-demo-ui.md,
docs/concepts/router-orchestrator.md)

This is where the separately-built capabilities become one request path:

    input guardrail → router → semantic cache → ONE path → output guardrail → (cache store)
                                                  ├─ portfolio : tool calling (Tier-1)
                                                  ├─ kb_fact   : keyed fact lookup (Tier-2)
                                                  ├─ rag       : embed → hybrid search →
                                                  │              rerank → cited answer (Tier-3)
                                                  ├─ news      : MCP server tools
                                                  ├─ research  : bounded agent loop (ADR-008)
                                                  └─ chat      : plain reply

Each stage yields a `TraceStep` (see trace.py) so the UI can animate the flow diagram and
show readable logs, and tests can assert the trajectory ("this question used RAG").

Live vs offline: with an API key every LLM stage is real. Without one, each LLM stage is
replaced by a labelled deterministic stand-in (keyword router, keyword tool choice, template
answers, extractive RAG, fixed research plan). Everything that is NOT an LLM — Postgres,
pgvector search, the MCP server, the guardrails, the cache, the P&L maths — runs for real in
both modes. That split is itself the lesson: most of an "AI system" is ordinary software.

Hard rules honoured here: the LLM never computes numbers (tools/templates do); every loop is
bounded (ChatEngine max iterations, ResearchAgent budgets); retrieved text and headlines are
passed as delimited data, never as instructions.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

from portfoliopilot.adapters.cache.semantic import InMemorySemanticCache
from portfoliopilot.agents.chat.engine import TurnEngine
from portfoliopilot.agents.codemode.mcp_bridge import MCPServerLike, unwrap_tool_result
from portfoliopilot.agents.orchestrator import answers
from portfoliopilot.agents.orchestrator.research import ResearchAgent
from portfoliopilot.agents.orchestrator.router import Route, classify_route
from portfoliopilot.agents.orchestrator.trace import Node, Status, TraceStep
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.rag.synthesize import synthesize_answer
from portfoliopilot.agents.runtime.budgets import Budgets
from portfoliopilot.agents.runtime.errors import AgentToolError, FailureClass
from portfoliopilot.agents.tools.registry import (
    ToolArgsError,
    ToolContext,
    ToolPermissionError,
    ToolRegistry,
    ToolScope,
)
from portfoliopilot.domain.guardrails import (
    ADVICE_INPUT_CHECK,
    ADVICE_OUTPUT_CHECK,
    ADVICE_REFUSAL,
    ClassifierCheck,
    ClassifierResult,
    is_advice_request,
    sanitize_output,
    should_block,
)
from portfoliopilot.domain.intent import (
    find_tickers,
    keyword_route,
    parse_fact_query,
    strip_company_names,
)
from portfoliopilot.domain.llm import LLMProvider, LLMResponse, Message, Role, ToolSpec
from portfoliopilot.domain.ports import TextClassifier
from portfoliopilot.domain.rag import Embedder, Fact, Reranker, RetrievedChunk

# Rerank scores below this mean "nothing relevant" (same floor the RAG synthesizer uses).
_RELEVANCE_FLOOR = 0.01
_RERANK_TOP_K = 3
_MODEL_IN_SYSTEM = re.compile(r"\(([\w./:-]+)\)\s*$")
# Only answers that are the same for every user and change slowly are cacheable.
_CACHEABLE = {Route.RAG, Route.KB_FACT}

_ROUTE_REASON = {
    Route.PORTFOLIO: "about your own holdings, prices or P&L → deterministic tools (Tier-1)",
    Route.KB_FACT: "asks for one exact fact → keyed knowledge-base lookup (Tier-2)",
    Route.RAG: "asks what a filing says → search the documents (Tier-3 RAG)",
    Route.NEWS: "asks for recent news → the news MCP server",
    Route.RESEARCH: "needs several sources combined → multi-step agent loop",
    Route.CHAT: "general conversation → plain reply",
}

# What each tool touches, in plain words, for the trace.
TOOL_SYSTEMS = {
    "get_holdings": "Postgres · holdings table",
    "get_quotes": "Quote provider (delayed prices)",
    "compute_pnl": "Postgres + quote provider → domain/pnl.py (Decimal maths)",
    "get_watchlist": "Postgres · watchlists table",
    "search_news": "News MCP server",
    "latest_headlines": "News MCP server",
}


class ExplainedSearcher(Protocol):
    async def search_explained(
        self,
        query_text: str,
        query_embedding: Sequence[float],
        *,
        ticker: str | None = None,
        k_each: int = 20,
        limit: int = 20,
    ) -> tuple[list[RetrievedChunk], list[RetrievedChunk], list[RetrievedChunk]]: ...


FactLookup = Callable[[str, str], Awaitable[list[Fact]]]


@dataclass(frozen=True)
class TurnEvent:
    type: str  # "step" | "tool" | "final"
    data: dict[str, Any]


@dataclass
class LLMCall:
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    ms: int
    cached_tokens: int = 0


class MeteredLLM:
    """LLMProvider decorator that records every call, so each step can show its own usage."""

    def __init__(self, inner: LLMProvider) -> None:
        self._inner = inner
        self.calls: list[LLMCall] = []

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        started = time.perf_counter()
        response = await self._inner.complete(
            messages, model=model, tools=tools, temperature=temperature, max_tokens=max_tokens
        )
        self.calls.append(
            LLMCall(
                model=response.model or model,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                cost_usd=response.usage.cost_usd,
                ms=round((time.perf_counter() - started) * 1000),
                cached_tokens=response.usage.cached_input_tokens,
            )
        )
        return response


@dataclass
class TurnDeps:
    """Everything a turn may touch — injected, so tests swap any of it for a fake."""

    live: bool
    llm: LLMProvider
    small_model: str
    large_model: str
    chat_engine: Callable[[LLMProvider], TurnEngine]
    registry: ToolRegistry  # read tools + MCP news tools
    tool_ctx: ToolContext
    embedder: Embedder
    embedder_name: str
    searcher: ExplainedSearcher
    reranker: Reranker
    fact_lookup: FactLookup
    news_server: MCPServerLike
    cache: InMemorySemanticCache
    prompts: PromptLibrary
    allowed_scopes: set[ToolScope]
    budgets: Budgets = field(default_factory=Budgets)
    cache_epoch: int = 0
    # Advice guardrail layers 2-3 (ADR-010); None = keyword rules only.
    advice_classifier: TextClassifier | None = None
    advice_threshold: float = 0.5


@dataclass
class _Turn:
    """Mutable per-turn state."""

    route: Route = Route.CHAT
    text: str = ""
    citations: list[str] = field(default_factory=list)
    stopped_reason: str = "completed"
    cacheable: bool = False
    query_embedding: list[float] | None = None
    prompt_refs: list[str] = field(default_factory=list)


class TurnOrchestrator:
    def __init__(self, deps: TurnDeps) -> None:
        self._d = deps
        self._llm = MeteredLLM(deps.llm)
        # Classifier calls are metered separately (they don't go through MeteredLLM) and
        # added to the turn's totals in _final.
        self._classifier_calls: list[LLMCall] = []

    @property
    def _classifier(self) -> TextClassifier | None:
        return self._d.advice_classifier if self._d.live else None

    @property
    def mode(self) -> str:
        return "live" if self._d.live else "offline"

    async def run(self, message: str, history: Sequence[Message]) -> AsyncIterator[TurnEvent]:
        started = time.perf_counter()
        turn = _Turn()

        # 1. Input guardrail (layer 1: keyword rules; layer 2: classifier) --------------
        classifier = self._classifier
        guard = self._step(
            "guard_in",
            Node.GUARD_IN,
            "Input guardrail",
            "Keyword rules" + (f" + {classifier.name}" if classifier else " (no AI)"),
            ["guardrails", "advice_classifier"] if classifier else ["guardrails"],
        )
        yield self._emit(guard)
        if is_advice_request(message):
            guard.log("Layer 1 · keyword rules: matched an investment-advice phrasing.")
            guard.log("Blocked before any model ran: zero cost, nothing to talk around.")
            yield self._emit(guard.finish(Status.BLOCKED))
            turn.route, turn.text, turn.stopped_reason = Route.CHAT, ADVICE_REFUSAL, "guardrail"
            yield self._final(turn, started, blocked=True)
            return
        guard.log("Layer 1 · keyword rules: none of the advice phrasings matched.")
        verdict: asyncio.Task[ClassifierResult] | None = None
        if classifier is None:
            guard.log(
                "No classifier in offline mode, so a rephrased advice question can get "
                "through here (the model's own instructions are the backstop)."
            )
            yield self._emit(guard.finish())
        else:
            # Runs at the same time as the router, so the second layer adds no waiting.
            verdict = asyncio.create_task(self._timed(classifier, message, ADVICE_INPUT_CHECK))
            guard.log(f"Layer 2 · asking {classifier.name}, in parallel with the router…")
            yield self._emit(guard)

        # 2. Router ------------------------------------------------------------------------
        async for event in self._route(message, turn):
            yield event

        if verdict is not None:
            blocked = await self._judge(guard, verdict, ADVICE_INPUT_CHECK, "question")
            yield self._emit(guard.finish(Status.BLOCKED if blocked else Status.DONE))
            if blocked:
                turn.text, turn.stopped_reason = ADVICE_REFUSAL, "guardrail"
                yield self._final(turn, started, blocked=True)
                return
        llm_calls_before_path = len(self._llm.calls)

        # 3. Semantic cache ----------------------------------------------------------------
        hit = False
        async for event in self._cache_lookup(message, turn):
            if event.type == "cache_hit":
                hit = True
            else:
                yield event
        if hit:
            yield self._final(turn, started, cached=True)
            return

        # 4. The chosen path -----------------------------------------------------------------
        handlers = {
            Route.PORTFOLIO: self._portfolio,
            Route.KB_FACT: self._kb_fact,
            Route.RAG: self._rag,
            Route.NEWS: self._news,
            Route.RESEARCH: self._research,
            Route.CHAT: self._chat,
        }
        async for event in handlers[turn.route](message, history, turn):
            yield event

        # 5. Output guardrail (sanitize; layer 3: does the answer recommend a trade?) ------
        model_wrote = len(self._llm.calls) > llm_calls_before_path
        check_answer = classifier is not None and model_wrote and turn.text.strip() != ""
        out = self._step(
            "guard_out",
            Node.GUARD_OUT,
            "Output guardrail",
            "Python rules" + (f" + {classifier.name}" if check_answer and classifier else ""),
            ["guardrails", "advice_classifier"] if check_answer else ["guardrails"],
        )
        clean = sanitize_output(turn.text)
        out.log(
            "Stripped HTML tags from the answer."
            if clean != turn.text
            else "Answer checked for HTML/script tags: none found."
        )
        turn.text = clean
        status = Status.DONE
        if check_answer and classifier is not None:
            yield self._emit(out)
            task = asyncio.create_task(self._timed(classifier, turn.text, ADVICE_OUTPUT_CHECK))
            if await self._judge(out, task, ADVICE_OUTPUT_CHECK, "answer"):
                turn.text, turn.stopped_reason, turn.cacheable = ADVICE_REFUSAL, "guardrail", False
                out.log("Replaced the answer with the standard refusal.")
                status = Status.BLOCKED
        elif not model_wrote:
            out.log("No model wrote this answer (tool/template/lookup), so no advice check.")
        yield self._emit(out.finish(status))

        # 6. Cache store ---------------------------------------------------------------------
        if turn.cacheable and turn.query_embedding is not None:
            self._d.cache.put(turn.query_embedding, turn.text, epoch=self._d.cache_epoch)
            step = self._step(
                "cache_store",
                Node.CACHE,
                "Save to semantic cache",
                "In-memory cache",
                ["semantic_cache"],
            )
            step.log("Stored this answer. Ask the same question again to see a cache hit.")
            yield self._emit(step.finish())

        yield self._final(turn, started)

    # --- stages ----------------------------------------------------------------------------

    async def _route(self, message: str, turn: _Turn) -> AsyncIterator[TurnEvent]:
        if self._d.live:
            step = self._step(
                "router",
                Node.ROUTER,
                "Router: which path?",
                f"LLM · small model ({self._d.small_model})",
                ["routing", "prompt_versioning"],
            )
            yield self._emit(step)
            mark = len(self._llm.calls)
            ref = self._d.prompts.load("router").ref
            turn.prompt_refs.append(ref)
            try:
                turn.route = await classify_route(self._llm, self._d.small_model, message)
                step.log(f"Asked the small, cheap model to classify the question (prompt {ref}).")
            except Exception as exc:  # provider down → fail safe to rules, don't crash the turn
                turn.route = Route(keyword_route(message))
                step.log(f"LLM router failed ({type(exc).__name__}); used keyword rules instead.")
            self._log_llm(step, mark)
        else:
            step = self._step(
                "router",
                Node.ROUTER,
                "Router: which path?",
                "Keyword rules (offline stand-in for the small LLM)",
                ["routing"],
            )
            yield self._emit(step)
            turn.route = Route(keyword_route(message))
            step.log("Offline mode: matched keywords instead of asking a small LLM.")
        step.log(f"Route → {turn.route.value}: {_ROUTE_REASON[turn.route]}.")
        step.data = {"route": turn.route.value}
        yield self._emit(step.finish())

    async def _cache_lookup(self, message: str, turn: _Turn) -> AsyncIterator[TurnEvent]:
        step = self._step(
            "cache",
            Node.CACHE,
            "Semantic cache lookup",
            "In-memory cache",
            ["semantic_cache", "embeddings"],
        )
        if turn.route not in _CACHEABLE:
            step.log(
                f"Skipped: '{turn.route.value}' answers aren't cached — they're personal "
                "to you or change too quickly (prices, news)."
            )
            yield self._emit(step.finish(Status.SKIPPED))
            return
        yield self._emit(step)
        (vec,) = await self._d.embedder.embed([message])
        turn.query_embedding = list(vec)
        turn.cacheable = True
        cached = self._d.cache.get(turn.query_embedding, epoch=self._d.cache_epoch)
        step.log(f"Embedded the question ({len(vec)} numbers) with {self._d.embedder_name}.")
        if cached is None:
            step.log("No earlier question was similar enough (needs cosine similarity ≥ 0.95).")
            yield self._emit(step.finish())
            return
        step.log(
            "Hit: a near-identical question was answered recently. Reusing that answer, "
            "so no search and no LLM call this time."
        )
        turn.text = cached
        yield self._emit(step.finish(Status.HIT))
        yield TurnEvent("cache_hit", {})

    async def _portfolio(
        self, message: str, history: Sequence[Message], turn: _Turn
    ) -> AsyncIterator[TurnEvent]:
        if not self._d.live:
            async for event in self._portfolio_offline(message, turn):
                yield event
            return
        system = self._d.prompts.load("chat_system")
        turn.prompt_refs.append(system.ref)
        convo = [Message.system(system.text), *history, Message.user(message)]
        engine = self._d.chat_engine(self._llm)
        decide = self._step(
            "llm_plan",
            Node.PLANNER,
            "LLM decides which tools to call",
            f"LLM · large model ({engine.model})",
            ["tool_calling", "tool_scopes", "prompt_versioning"],
        )
        decide.log(f"The model sees only read-only tools: {self._tool_names()}.")
        yield self._emit(decide)
        mark = len(self._llm.calls)
        n = 0
        async for chat_event in engine.run_events(convo, self._d.tool_ctx):
            if chat_event.type == "tool":
                n += 1
                yield TurnEvent("tool", chat_event.data)  # backward-compatible chip event
                yield self._emit(self._tool_step(n, chat_event.data))
            elif chat_event.type == "code":
                code = self._step(
                    f"code{n}",
                    Node.PLANNER,
                    "LLM wrote a program (Code Mode)",
                    "Sandboxed Python",
                    ["tool_calling"],
                )
                code.data = {"code": str(chat_event.data.get("code", ""))[:2000]}
                yield self._emit(code.finish())
            elif chat_event.type == "final":
                turn.text = chat_event.data.get("text", "")
                turn.stopped_reason = chat_event.data.get("stopped_reason", "completed")
        decide.log(
            f"Called {n} tool(s), then wrote the answer from their results. "
            "Numbers come from the tools; the model only phrases them."
        )
        self._log_llm(decide, mark)
        yield self._emit(decide.finish())

    async def _portfolio_offline(self, message: str, turn: _Turn) -> AsyncIterator[TurnEvent]:
        plan = answers.offline_portfolio_plan(message)
        decide = self._step(
            "llm_plan",
            Node.PLANNER,
            "Choose tools",
            "Keyword rules (offline stand-in for LLM tool calling)",
            ["tool_calling", "tool_scopes"],
        )
        decide.log(
            f"Offline mode: picked {', '.join(t for t, _ in plan)} by keywords. "
            "In live mode the LLM reads the tool descriptions and chooses."
        )
        yield self._emit(decide.finish())
        results: dict[str, Any] = {}
        for i, (name, args) in enumerate(plan, start=1):
            result_json, error = await self._invoke(name, args)
            data = {"name": name, "arguments": args, "result": result_json, "error": error}
            yield TurnEvent("tool", data)
            yield self._emit(self._tool_step(i, data))
            if error is None:
                results[name] = json.loads(result_json)
        writer = self._step(
            "answer",
            Node.LLM,
            "Write the answer",
            "Template (offline stand-in for the LLM)",
            ["deterministic_pnl"],
        )
        turn.text = answers.format_tool_results(results)
        writer.log(
            "Formatted the tool results with a fixed template. No maths happens here: "
            "every number was computed by the tools."
        )
        yield self._emit(writer.finish())

    async def _kb_fact(
        self, message: str, history: Sequence[Message], turn: _Turn
    ) -> AsyncIterator[TurnEvent]:
        step = self._step(
            "kb", Node.KB, "Knowledge-base lookup", "Postgres · facts table", ["kb_fact"]
        )
        yield self._emit(step)
        key = parse_fact_query(message)
        if key is None:
            step.log("Couldn't turn the question into an exact key (company + fact type).")
            step.log("Falling back to document search (Tier-3).")
            yield self._emit(step.finish(Status.SKIPPED))
            turn.route = Route.RAG
            async for event in self._rag(message, history, turn):
                yield event
            return
        step.log(f"Parsed key: ticker={key.ticker}, kind={key.kind}.")
        step.log(f"SELECT … FROM facts WHERE ticker = '{key.ticker}' AND kind = '{key.kind}'")
        facts = await self._d.fact_lookup(key.ticker, key.kind)
        if not facts:
            step.log("No stored fact for that key → falling back to document search (Tier-3).")
            yield self._emit(step.finish(Status.SKIPPED))
            turn.route = Route.RAG
            async for event in self._rag(message, history, turn):
                yield event
            return
        step.log(
            f"Found {len(facts)} fact(s). Exact match, no model involved, nothing to hallucinate."
        )
        step.data = {"facts": [f.model_dump(mode="json") for f in facts]}
        turn.text = "\n\n".join(answers.format_fact(f) for f in facts)
        turn.citations = sorted({f.source for f in facts})
        yield self._emit(step.finish())

    async def _rag(
        self, message: str, history: Sequence[Message], turn: _Turn
    ) -> AsyncIterator[TurnEvent]:
        tickers = find_tickers(message)
        ticker = tickers[0] if tickers else None

        embed = self._step(
            "rag_embed", Node.RAG, "Embed the question", self._d.embedder_name, ["embeddings"]
        )
        yield self._emit(embed)
        if turn.query_embedding is None:
            (vec,) = await self._d.embedder.embed([message])
            turn.query_embedding = list(vec)
        embed.log(
            f"Turned the question into {len(turn.query_embedding)} numbers, so it can be "
            "compared by meaning with every stored chunk."
        )
        yield self._emit(embed.finish())

        search = self._step(
            "rag_search",
            Node.RAG,
            "Hybrid search",
            "Postgres · pgvector + full-text index",
            ["hybrid_search", "contextual_retrieval"],
        )
        yield self._emit(search)
        bm25, vector, fused = await self._d.searcher.search_explained(
            message, turn.query_embedding, ticker=ticker
        )
        if ticker:
            search.log(f"Filtered to {ticker}'s documents (company named in the question).")
        search.log(
            f"Keyword search (BM25) found {len(bm25)}; vector search found "
            f"{len(vector)}; merged with Reciprocal Rank Fusion → {len(fused)}."
        )
        search.data = {"bm25": _rows(bm25), "vector": _rows(vector), "fused": _rows(fused)}
        yield self._emit(search.finish())

        rerank = self._step(
            "rag_rerank", Node.RAG, "Rerank", "Lexical reranker (Python)", ["rerank"]
        )
        yield self._emit(rerank)
        # Search is already filtered to the company, so rank on the topic words only.
        rerank_query = (strip_company_names(message) or message) if ticker else message
        if rerank_query != message:
            rerank.log(f"Ranking on the topic words: “{rerank_query}” (company already filtered).")
        top = await self._d.reranker.rerank(rerank_query, fused, top_k=_RERANK_TOP_K)
        relevant = [c for c in top if c.score >= _RELEVANCE_FLOOR]
        rerank.log(
            f"Re-scored the candidates and kept the best {len(top)}; "
            f"{len(relevant)} passed the relevance floor."
        )
        rerank.data = {"top": _rows(top)}
        yield self._emit(rerank.finish())

        if not relevant:
            turn.text = "I don't have information about that in the filings I've ingested."
            turn.stopped_reason = "refused"
            turn.cacheable = False
            note = self._step("rag_answer", Node.LLM, "Refuse", "Python rule", ["grounded_answer"])
            note.log(
                "Nothing relevant was retrieved, so the system refuses instead of guessing. "
                "No LLM call is made."
            )
            yield self._emit(note.finish())
            return

        turn.citations = [c.citation for c in relevant]
        if not self._d.live:
            note = self._step(
                "rag_answer",
                Node.LLM,
                "Answer from passages",
                "Template (offline stand-in for the LLM)",
                ["grounded_answer"],
            )
            turn.text = answers.format_extractive_rag(message, relevant)
            note.log(
                "Offline mode: quoting the top passage with its citation. With a key, an "
                "LLM writes a short answer using ONLY these passages."
            )
            yield self._emit(note.finish())
            return

        ref = self._d.prompts.load("rag_answer").ref
        turn.prompt_refs.append(ref)
        note = self._step(
            "rag_answer",
            Node.LLM,
            "Write a cited answer",
            f"LLM · large model ({self._d.large_model})",
            ["grounded_answer", "prompt_versioning"],
        )
        note.log(
            f"Sent the question plus {len(relevant)} numbered passages (prompt {ref}). "
            "The passages are wrapped as data, not instructions."
        )
        yield self._emit(note)
        mark = len(self._llm.calls)
        result = await synthesize_answer(self._llm, self._d.large_model, message, relevant)
        turn.text = result.answer
        if result.refused:
            turn.citations, turn.stopped_reason, turn.cacheable = [], "refused", False
            note.log("The model said the passages don't answer the question, so it refused.")
        self._log_llm(note, mark)
        yield self._emit(note.finish())

    async def _news(
        self, message: str, history: Sequence[Message], turn: _Turn
    ) -> AsyncIterator[TurnEvent]:
        discover = self._step(
            "mcp_list", Node.NEWS, "Discover MCP tools", "News MCP server (list_tools)", ["mcp"]
        )
        yield self._emit(discover)
        tools = await self._d.news_server.list_tools()
        discover.log(
            "Asked the MCP server what it offers: " + ", ".join(f"{t.name}()" for t in tools) + "."
        )
        discover.log("Any MCP client (Claude Desktop too) discovers tools the same way.")
        yield self._emit(discover.finish())

        tickers = find_tickers(message)
        source = "named in your question"
        if not tickers and "watchlist" in message.lower():
            raw, _ = await self._invoke("get_watchlist", {"name": "My Watchlist"})
            data = json.loads(raw)
            # A missing watchlist comes back as an error observation, not an exception.
            if isinstance(data, dict) and isinstance(data.get("tickers"), list):
                tickers, source = data["tickers"], "on your watchlist"
            else:
                source = "in your holdings (no watchlist found)"
        if not tickers:
            raw, _ = await self._invoke("get_holdings", {})
            data = json.loads(raw)
            tickers = [h["ticker"] for h in data] if isinstance(data, list) else []
            if source == "named in your question":
                source = "in your holdings"

        call = self._step(
            "mcp_call", Node.NEWS, "Call latest_headlines()", "News MCP server (call_tool)", ["mcp"]
        )
        call.log(f"Tickers {source}: {', '.join(tickers)}.")
        yield self._emit(call)
        headlines = unwrap_tool_result(
            await self._d.news_server.call_tool("latest_headlines", {"watchlist": tickers})
        )
        headlines = headlines if isinstance(headlines, list) else []
        call.log(f"The server returned {len(headlines)} headline(s) (synthetic feed).")
        call.data = {"headlines": headlines}
        yield self._emit(call.finish())

        if not self._d.live or not headlines:
            writer = self._step(
                "answer",
                Node.LLM,
                "List the headlines",
                "Template (no LLM needed)" if headlines else "Python rule",
                ["mcp"],
            )
            turn.text = answers.format_headlines(headlines)
            writer.log(
                "Listed the headlines as returned."
                + ("" if self._d.live else " With a key, an LLM summarizes them by theme.")
            )
            yield self._emit(writer.finish())
            return
        prompt = self._d.prompts.load("news_summary")
        turn.prompt_refs.append(prompt.ref)
        writer = self._step(
            "answer",
            Node.LLM,
            "Summarize the headlines",
            f"LLM · small model ({self._d.small_model})",
            ["prompt_versioning", "provider_abstraction"],
        )
        yield self._emit(writer)
        mark = len(self._llm.calls)
        block = "\n".join(f"- [{h['ticker']}] {h['title']}" for h in headlines)
        response = await self._llm.complete(
            [
                Message(role=Role.SYSTEM, content=prompt.text),
                Message.user(f"QUESTION: {message}\n<headlines>\n{block}\n</headlines>"),
            ],
            model=self._d.small_model,
            max_tokens=300,
        )
        turn.text = (response.message.content or "").strip() or answers.format_headlines(headlines)
        writer.log(f"Small model grouped the headlines by theme (prompt {prompt.ref}).")
        self._log_llm(writer, mark)
        yield self._emit(writer.finish())

    async def _research(
        self, message: str, history: Sequence[Message], turn: _Turn
    ) -> AsyncIterator[TurnEvent]:
        b = self._d.budgets
        plan = self._step(
            "agent",
            Node.RESEARCH,
            "Agent loop",
            f"LLM · large model ({self._d.large_model})"
            if self._d.live
            else "Fixed plan (offline stand-in for the agent)",
            ["agent_loop", "tool_calling"],
        )
        plan.log(
            f"Budgets: max {b.max_iterations} steps, ${b.max_cost_usd} cost, "
            f"{b.wall_clock_seconds:.0f}s wall clock, stall detection on repeats."
        )
        yield self._emit(plan)
        if not self._d.live:
            async for event in self._research_offline(plan, turn):
                yield event
            return

        queue: asyncio.Queue[TurnEvent] = asyncio.Queue()
        n = 0

        async def execute(name: str, arguments: dict[str, object]) -> str:
            nonlocal n
            n += 1
            result, error = await self._invoke(name, dict(arguments))
            data = {"name": name, "arguments": arguments, "result": result, "error": error}
            await queue.put(TurnEvent("tool", data))
            await queue.put(self._emit(self._tool_step(n, data, node=Node.RESEARCH)))
            if error is not None:
                raise AgentToolError(error, FailureClass.PERMANENT)
            return result

        prompt = self._d.prompts.load("research_agent")
        turn.prompt_refs.append(prompt.ref)
        agent = ResearchAgent(
            self._llm,
            execute,
            self._d.registry.specs(self._d.allowed_scopes),
            model=self._d.large_model,
            budgets=b,
        )
        mark = len(self._llm.calls)
        task = asyncio.create_task(agent.run(f"chat-{uuid.uuid4().hex[:8]}", message))
        while not task.done() or not queue.empty():
            try:
                yield await asyncio.wait_for(queue.get(), timeout=0.2)
            except TimeoutError:
                continue
        result = task.result()
        turn.text = result.final_text
        turn.stopped_reason = result.stopped_reason
        plan.log(
            f"The model planned {len(result.trajectory)} tool call(s) on its own: "
            f"{' → '.join(result.trajectory) or 'none'}. Stopped: {result.stopped_reason}."
        )
        self._log_llm(plan, mark)
        yield self._emit(plan.finish())

    async def _research_offline(self, plan: TraceStep, turn: _Turn) -> AsyncIterator[TurnEvent]:
        pnl_raw, _ = await self._invoke("compute_pnl", {"worst_first": True})
        data: dict[str, Any] = {
            "name": "compute_pnl",
            "arguments": {"worst_first": True},
            "result": pnl_raw,
            "error": None,
        }
        yield self._emit(self._tool_step(1, data, node=Node.RESEARCH))
        pnl = json.loads(pnl_raw)
        tickers = [p["ticker"] for p in pnl["positions"]]
        news_raw, _ = await self._invoke("latest_headlines", {"watchlist": tickers})
        data = {
            "name": "latest_headlines",
            "arguments": {"watchlist": tickers},
            "result": news_raw,
            "error": None,
        }
        yield self._emit(self._tool_step(2, data, node=Node.RESEARCH))
        headlines = json.loads(news_raw)
        turn.text = answers.format_research(pnl, headlines if isinstance(headlines, list) else [])
        plan.log(
            "Offline mode: ran a fixed plan (P&L, then news for each holding). With a key, "
            "the LLM decides the steps itself and can adapt when a tool fails."
        )
        yield self._emit(plan.finish())

    async def _chat(
        self, message: str, history: Sequence[Message], turn: _Turn
    ) -> AsyncIterator[TurnEvent]:
        if not self._d.live:
            step = self._step("chat", Node.CHAT, "General reply", "Template (offline)", [])
            turn.text = answers.CHAT_HELP
            step.log("Offline mode: no LLM for open conversation, so here is what I can do.")
            yield self._emit(step.finish())
            return
        system = self._d.prompts.load("chat_system")
        turn.prompt_refs.append(system.ref)
        step = self._step(
            "chat",
            Node.CHAT,
            "General reply",
            f"LLM · large model ({self._d.large_model})",
            ["prompt_versioning", "memory"],
        )
        yield self._emit(step)
        mark = len(self._llm.calls)
        response = await self._llm.complete(
            [Message.system(system.text), *history, Message.user(message)],
            model=self._d.large_model,
            max_tokens=400,
        )
        turn.text = response.message.content or ""
        step.log(f"Replied with the conversation so far as context (prompt {system.ref}).")
        self._log_llm(step, mark)
        yield self._emit(step.finish())

    # --- helpers ---------------------------------------------------------------------------

    async def _invoke(self, name: str, args: dict[str, Any]) -> tuple[str, str | None]:
        try:
            result = await self._d.registry.invoke(
                name, args, self._d.tool_ctx, allowed=self._d.allowed_scopes
            )
            return result, None
        except (ToolArgsError, ToolPermissionError) as exc:
            return json.dumps({"error": str(exc)}), str(exc)

    def _tool_step(self, n: int, data: dict[str, Any], node: Node = Node.TOOLS) -> TraceStep:
        name = str(data["name"])
        concepts = ["tool_calling", "tool_scopes"]
        if name == "compute_pnl":
            concepts.append("deterministic_pnl")
        if name in ("latest_headlines", "search_news"):
            concepts = ["mcp", "tool_calling"]
        step = self._step(
            f"tool{n}-{name}", node, f"Tool: {name}()", TOOL_SYSTEMS.get(name, "Tool"), concepts
        )
        step.log(f"Arguments: {json.dumps(data.get('arguments') or {})}")
        if data.get("error"):
            step.log(f"Error returned to the model as an observation: {data['error']}")
            step.data = {"result": data.get("result")}
            return step.finish(Status.ERROR)
        step.log(_summarize_result(name, str(data.get("result", ""))))
        step.data = {"result": _truncate(str(data.get("result", "")), 4000)}
        return step.finish()

    def _tool_names(self) -> str:
        return ", ".join(t.name for t in self._d.registry.tools(self._d.allowed_scopes))

    async def _timed(
        self, classifier: TextClassifier, text: str, check: ClassifierCheck
    ) -> ClassifierResult:
        started = time.perf_counter()
        result = await classifier.classify(text, check)
        self._classifier_calls.append(
            LLMCall(
                model=result.model,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                cost_usd=result.cost_usd,
                ms=round((time.perf_counter() - started) * 1000),
            )
        )
        return result

    async def _judge(
        self,
        step: TraceStep,
        task: asyncio.Task[ClassifierResult],
        check: ClassifierCheck,
        what: str,
    ) -> bool:
        """Await a classifier verdict and log it. On failure: fall back, don't block."""
        layer = "Layer 2" if what == "question" else "Layer 3"
        try:
            result = await task
        except Exception as exc:  # provider down / bad reply → degrade to keyword rules
            step.log(
                f"{layer} · classifier failed ({type(exc).__name__}); continuing on keyword "
                "rules only. Failing open is deliberate (ADR-010): an outage shouldn't block "
                "every question."
            )
            return False
        p = result.probability(check.positive)
        threshold = self._d.advice_threshold
        blocked = should_block(result, check, threshold)
        step.log(
            f"{layer} · {what} classified as '{result.label}': "
            f"P({check.positive}) = {p:.2f} vs threshold {threshold:.2f} → "
            + ("BLOCK." if blocked else "allow.")
        )
        if result.reason:
            step.log(f"Classifier's reason: {result.reason}")
        call = self._classifier_calls[-1]
        step.log(
            f"1 classifier call: {call.input_tokens} tokens in, {call.output_tokens} out, "
            f"${call.cost_usd:.6f}, {call.ms} ms."
        )
        step.data = {
            **step.data,
            "classifier": {
                "model": result.model,
                "question": check.instructions,
                "probabilities": {k: round(v, 4) for k, v in result.probabilities.items()},
                "threshold": threshold,
                "blocked": blocked,
            },
        }
        return blocked

    def _log_llm(self, step: TraceStep, mark: int) -> None:
        calls = self._llm.calls[mark:]
        if not calls:
            return
        tokens_in = sum(c.input_tokens for c in calls)
        tokens_out = sum(c.output_tokens for c in calls)
        cost = sum((c.cost_usd for c in calls), Decimal("0"))
        cached = sum(c.cached_tokens for c in calls)
        cache_note = f" ({cached} of them from the prompt cache)" if cached else ""
        step.log(
            f"{len(calls)} LLM call(s): {tokens_in} tokens in{cache_note}, {tokens_out} out, "
            f"${cost:.5f}."
        )
        step.data = {
            **step.data,
            "llm_calls": [
                {
                    "model": c.model,
                    "input_tokens": c.input_tokens,
                    "output_tokens": c.output_tokens,
                    "cached_tokens": c.cached_tokens,
                    "cost_usd": str(c.cost_usd),
                    "ms": c.ms,
                }
                for c in calls
            ],
        }

    @staticmethod
    def _step(id_: str, node: Node, title: str, system: str, concepts: list[str]) -> TraceStep:
        # "LLM · large model (gemini/gemini-3.5-flash)" → model "gemini/gemini-3.5-flash"
        match = _MODEL_IN_SYSTEM.search(system)
        model = match.group(1) if match else ""
        return TraceStep(
            id=id_, node=node, title=title, system=system, concepts=concepts, model=model
        )

    @staticmethod
    def _emit(step: TraceStep) -> TurnEvent:
        return TurnEvent("step", step.to_event())

    def _final(
        self, turn: _Turn, started: float, *, blocked: bool = False, cached: bool = False
    ) -> TurnEvent:
        calls = [*self._llm.calls, *self._classifier_calls]
        return TurnEvent(
            "final",
            {
                "text": turn.text,
                "route": "blocked" if blocked else turn.route.value,
                "cached": cached,
                "mode": self.mode,
                "citations": turn.citations,
                "stopped_reason": turn.stopped_reason,
                "prompts": turn.prompt_refs,
                "llm_calls": len(calls),
                "input_tokens": sum(c.input_tokens for c in calls),
                "output_tokens": sum(c.output_tokens for c in calls),
                "cached_tokens": sum(c.cached_tokens for c in calls),
                "cost_usd": str(sum((c.cost_usd for c in calls), Decimal("0"))),
                "duration_ms": round((time.perf_counter() - started) * 1000),
            },
        )


def _rows(chunks: Sequence[RetrievedChunk]) -> list[dict[str, Any]]:
    return [
        {
            "citation": c.citation,
            "ticker": c.ticker,
            "score": round(c.score, 4),
            "snippet": _truncate(c.text.replace("\n", " "), 220),
        }
        for c in chunks
    ]


def _truncate(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def _summarize_result(name: str, raw: str) -> str:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "Returned a result."
    if name == "compute_pnl" and isinstance(data, dict):
        return (
            f"Computed P&L for {len(data.get('positions', []))} positions: total "
            f"{data.get('total_unrealized_pnl')} ({data.get('total_unrealized_pnl_pct')}%)."
        )
    if name == "get_holdings" and isinstance(data, list):
        return f"Read {len(data)} holdings from the database."
    if name == "get_quotes" and isinstance(data, dict):
        return "Prices: " + ", ".join(f"{t} {q.get('price')}" for t, q in data.items()) + "."
    if name == "get_watchlist" and isinstance(data, dict):
        return f"Watchlist '{data.get('name')}': {', '.join(data.get('tickers', []))}."
    if isinstance(data, list):
        return f"Returned {len(data)} item(s)."
    return "Returned a result."
