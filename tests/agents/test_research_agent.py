"""Trajectory evals + chaos drill for the true agentic research loop (ADR-008 §7).

We assert the agent takes an *acceptable path* under scenarios (happy multi-step, ambiguous
ticker, news API down, stall, iteration cap) — not just a final answer. The LLM is scripted;
tools are an injected callback that can fail with taxonomy classes. Sleep is a no-op so
backoff retries don't slow the test.
"""

from __future__ import annotations

import json
from decimal import Decimal

from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.agents.orchestrator.research import ResearchAgent
from portfoliopilot.agents.runtime.budgets import Budgets
from portfoliopilot.agents.runtime.errors import AgentToolError, FailureClass
from portfoliopilot.domain.llm import LLMResponse, Message, Role, ToolCall, Usage


async def _no_sleep(_seconds: float) -> None:
    return None


def _call(cid: str, name: str, args: dict) -> LLMResponse:
    return LLMResponse(
        message=Message(
            role=Role.ASSISTANT, tool_calls=(ToolCall(id=cid, name=name, arguments=args),)
        ),
        model="m",
        usage=Usage(cost_usd=Decimal("0.001")),
    )


def _final(text: str) -> LLMResponse:
    return LLMResponse(message=Message(role=Role.ASSISTANT, content=text), model="m", usage=Usage())


def _agent(llm: FakeLLMProvider, execute, budgets: Budgets | None = None) -> ResearchAgent:
    return ResearchAgent(llm, execute, tools=[], model="m", budgets=budgets, sleep=_no_sleep)


async def test_happy_multistep_trajectory() -> None:
    async def execute(name: str, args: dict) -> str:
        return json.dumps({"ok": name})

    llm = FakeLLMProvider(
        [
            _call("1", "get_holdings", {}),
            _call("2", "search_news", {"ticker": "TCS"}),
            _final("Here is the comparison."),
        ]
    )
    result = await _agent(llm, execute).run("run-1", "compare my P&L with news")
    assert result.stopped_reason == "completed"
    assert result.trajectory == ["get_holdings", "search_news"]
    assert result.final_text == "Here is the comparison."


async def test_ambiguous_ticker_is_fed_back_and_agent_replans() -> None:
    async def execute(name: str, args: dict) -> str:
        if args.get("ticker") == "TATA":
            raise AgentToolError(
                "ticker not found — did you mean TATAMOTORS?", FailureClass.PERMANENT
            )
        return json.dumps({"price": "965.30"})

    llm = FakeLLMProvider(
        [
            _call("1", "get_quotes", {"ticker": "TATA"}),  # ambiguous -> permanent error
            _call("2", "get_quotes", {"ticker": "TATAMOTORS"}),  # re-planned
            _final("TATAMOTORS is ₹965.30."),
        ]
    )
    result = await _agent(llm, execute).run("run-1", "price of Tata?")
    assert result.stopped_reason == "completed"
    assert result.trajectory == ["get_quotes", "get_quotes"]  # tried again after the error
    assert "965.30" in result.final_text


async def test_news_api_down_transient_retries_then_partial() -> None:
    calls = {"n": 0}

    async def execute(name: str, args: dict) -> str:
        calls["n"] += 1
        raise AgentToolError("news API timeout", FailureClass.TRANSIENT)

    llm = FakeLLMProvider(
        [
            _call("1", "search_news", {"ticker": "INFY"}),
            _final("I couldn't reach the news source, but here's what I have."),
        ]
    )
    result = await _agent(llm, execute).run("run-1", "news on INFY?")
    # Transient policy retries (max_attempts=3) => 4 total attempts, then feeds error back.
    assert calls["n"] == 4
    assert result.stopped_reason == "completed"  # agent recovered gracefully, no crash


async def test_stalled_loop_trips_stall_budget() -> None:
    async def execute(name: str, args: dict) -> str:
        return json.dumps({"ok": True})

    # Model keeps making the identical call -> stall detection ends the run.
    llm = FakeLLMProvider([_call(str(i), "get_holdings", {}) for i in range(10)])
    result = await _agent(llm, execute, Budgets(max_iterations=99, stall_window=3)).run("r", "q")
    assert result.stopped_reason == "stalled"
    assert "couldn't fully complete" in result.final_text


async def test_iteration_budget_caps_the_run() -> None:
    async def execute(name: str, args: dict) -> str:
        return json.dumps({"ok": True})

    # Distinct calls (no stall) but the iteration cap stops it.
    llm = FakeLLMProvider([_call(str(i), f"tool_{i}", {"i": i}) for i in range(10)])
    result = await _agent(llm, execute, Budgets(max_iterations=3, stall_window=99)).run("r", "q")
    assert result.stopped_reason == "max_iterations"
    assert len(result.trajectory) == 3
