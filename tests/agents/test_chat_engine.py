"""Tests for the bounded chat tool-calling loop.

The FakeLLMProvider scripts the model's side of the conversation, so we can drive the loop
deterministically through every path: a clean tool-use turn, an argument-repair round, and
the iteration-budget cutoff. No network, no key.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.agents.chat.engine import ChatEngine
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import ToolContext
from portfoliopilot.domain.llm import LLMResponse, Message, Role, ToolCall, Usage
from portfoliopilot.domain.models import Holding

OWNER = "demo-user"


async def _context() -> ToolContext:
    portfolio = InMemoryPortfolioRepository()
    await portfolio.add_holding(
        Holding(
            ticker="TCS",
            quantity=Decimal("10"),
            buy_price=Decimal("3000"),
            buy_date=date(2024, 1, 1),
        ),
        owner=OWNER,
    )
    return ToolContext(
        portfolio_repo=portfolio,
        watchlist_repo=InMemoryWatchlistRepository(),
        quote_provider=FakeQuoteProvider(),
        owner=OWNER,
    )


def _tool_call_response(call_id: str, name: str, args: dict) -> LLMResponse:
    return LLMResponse(
        message=Message(
            role=Role.ASSISTANT,
            tool_calls=(ToolCall(id=call_id, name=name, arguments=args),),
        ),
        model="fake/model",
        usage=Usage(input_tokens=50, output_tokens=10, cost_usd=Decimal("0.0001")),
    )


def _engine(llm: FakeLLMProvider) -> ChatEngine:
    return ChatEngine(
        llm,
        build_default_registry(),
        model="fake/model",
        allowed_scopes=CHAT_ALLOWED_SCOPES,
        max_iterations=4,
    )


async def test_full_tool_use_turn() -> None:
    # Round 1: model asks to compute P&L. Round 2: model gives final text.
    llm = FakeLLMProvider(
        [
            _tool_call_response("c1", "compute_pnl", {"worst_first": True}),
            LLMResponse(
                message=Message(role=Role.ASSISTANT, content="Your P&L is +9800."),
                model="fake/model",
                usage=Usage(cost_usd=Decimal("0.0002")),
            ),
        ]
    )
    result = await _engine(llm).run([Message.user("What's my P&L?")], await _context())

    assert result.stopped_reason == "completed"
    assert result.final_text == "Your P&L is +9800."
    assert len(result.invocations) == 1
    assert result.invocations[0].name == "compute_pnl"
    assert result.invocations[0].error is None
    # Cost is accumulated across both model rounds.
    assert result.total_cost_usd == Decimal("0.0003")


async def test_argument_repair_round() -> None:
    # Round 1: model calls get_quotes with invalid (empty) tickers -> ToolArgsError fed back.
    # Round 2: model corrects the call. Round 3: final answer.
    llm = FakeLLMProvider(
        [
            _tool_call_response("c1", "get_quotes", {"tickers": []}),
            _tool_call_response("c2", "get_quotes", {"tickers": ["TCS"]}),
            LLMResponse(
                message=Message(role=Role.ASSISTANT, content="TCS is 3980."),
                model="fake/model",
                usage=Usage(),
            ),
        ]
    )
    result = await _engine(llm).run([Message.user("price of TCS?")], await _context())

    assert result.stopped_reason == "completed"
    assert len(result.invocations) == 2
    # First invocation recorded the validation error (the observation sent back).
    assert result.invocations[0].error is not None
    assert "Invalid arguments" in result.invocations[0].error
    # Second invocation succeeded.
    assert result.invocations[1].error is None
    assert "TCS" in result.invocations[1].result


async def test_bounded_loop_returns_partial_on_exhaustion() -> None:
    # Model never stops calling tools -> loop hits max_iterations and returns a partial.
    llm = FakeLLMProvider([_tool_call_response(f"c{i}", "get_holdings", {}) for i in range(10)])
    result = await _engine(llm).run([Message.user("loop forever")], await _context())

    assert result.stopped_reason == "max_iterations"
    assert "couldn't fully complete" in result.final_text
    # Exactly max_iterations tool rounds were executed, no more.
    assert len(result.invocations) == 4
