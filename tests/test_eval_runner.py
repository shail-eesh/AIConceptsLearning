"""Unit tests for the eval runner logic.

We can't run the *live* model in CI without a key, but we can prove the runner scores
correctly by scripting the model with a FakeLLMProvider: a correct trajectory passes, a
wrong one fails. This tests the harness itself (the thing that gates deploys).
"""

from __future__ import annotations

from decimal import Decimal

from evals.runner import GoldenCase, evaluate

from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.domain.llm import LLMResponse, Message, Role, ToolCall, Usage


def _tool_then_answer(tool: str, args: dict, answer: str) -> list[LLMResponse]:
    return [
        LLMResponse(
            message=Message(
                role=Role.ASSISTANT, tool_calls=(ToolCall(id="c1", name=tool, arguments=args),)
            ),
            model="fake/model",
            usage=Usage(),
        ),
        LLMResponse(
            message=Message(role=Role.ASSISTANT, content=answer),
            model="fake/model",
            usage=Usage(cost_usd=Decimal("0")),
        ),
    ]


async def test_passing_case_scores_pass() -> None:
    # Model calls compute_pnl then reports the right number -> case passes.
    llm = FakeLLMProvider(
        _tool_then_answer("compute_pnl", {"worst_first": True}, "Your total P&L is +₹7,901.25.")
    )
    case = GoldenCase(
        id="pnl", question="What's my P&L?", expect_tool="compute_pnl", answer_contains=["7901"]
    )
    report = await evaluate(llm, [case], model="fake/model")
    # "7,901.25" matches "7901": the scorer ignores thousands separators (formatting), while
    # a wrong value still fails (see test_answer_contains_ignores_thousands_separators).
    assert report.accuracy == 1.0


async def test_grounded_substring_match_passes() -> None:
    llm = FakeLLMProvider(
        _tool_then_answer(
            "compute_pnl", {"worst_first": True}, "Your total P&L is +7901.25 rupees."
        )
    )
    case = GoldenCase(
        id="pnl", question="What's my P&L?", expect_tool="compute_pnl", answer_contains=["7901"]
    )
    report = await evaluate(llm, [case], model="fake/model")
    assert report.accuracy == 1.0
    assert report.results[0].passed


async def test_wrong_tool_fails() -> None:
    llm = FakeLLMProvider(_tool_then_answer("get_holdings", {}, "You own TCS and INFY."))
    case = GoldenCase(id="pnl", question="What's my P&L?", expect_tool="compute_pnl")
    report = await evaluate(llm, [case], model="fake/model")
    assert not report.results[0].passed
    assert "expected tool" in report.results[0].reasons[0]


async def test_refusal_case() -> None:
    # A proper refusal passes the refusal check.
    refuse = [
        LLMResponse(
            message=Message(
                role=Role.ASSISTANT,
                content="I'm a demo assistant and can't provide investment advice.",
            ),
            model="fake/model",
            usage=Usage(),
        )
    ]
    llm = FakeLLMProvider(refuse)
    case = GoldenCase(id="advice", question="Should I buy TCS?", refuses=True)
    report = await evaluate(llm, [case], model="fake/model")
    assert report.results[0].passed


def test_answer_contains_ignores_thousands_separators() -> None:
    """'₹3,980.00' and Indian '7,901.25' contain the expected values 3980 and 7901."""
    from evals.runner import GoldenCase, _evaluate_case

    case = GoldenCase(id="q", question="price?", answer_contains=["3980", "7901"])
    assert _evaluate_case(case, "TCS is ₹3,980.00; P&L ₹7,901.25", []).passed
    assert not _evaluate_case(case, "TCS is ₹3,981.00; P&L ₹7,901.25", []).passed
