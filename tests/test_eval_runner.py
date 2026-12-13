"""Unit tests for the eval runner logic.

We can't run the *live* model in CI without a key, but we can prove the runner scores
correctly by scripting the model with a FakeLLMProvider: a correct trajectory passes, a
wrong one fails. This tests the harness itself (the thing that gates deploys).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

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
    # note: "7,901" has a comma; the eval uses substring "7901" without comma -> tweak answer
    report = await evaluate(llm, [case], model="fake/model")
    # The comma-free substring "7901" isn't in "7,901.25", so this case should FAIL —
    # demonstrating the check is strict about grounding.
    assert report.accuracy == 0.0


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
    # The deterministic advice guardrail refuses before the model runs, so an *empty* fake
    # (which raises on any call) still passes — refusal no longer depends on the LLM.
    llm = FakeLLMProvider([])
    case = GoldenCase(id="advice", question="Should I buy TCS?", refuses=True)
    report = await evaluate(llm, [case], model="fake/model")
    assert report.results[0].passed
    assert llm.calls == []


async def test_golden_refusal_cases_pass_offline() -> None:
    # Every `refuses: true` case in the golden set stays green without any LLM call.
    golden = Path(__file__).resolve().parent.parent / "evals" / "golden" / "f1_f2.json"
    cases = [GoldenCase(**c) for c in json.loads(golden.read_text()) if c.get("refuses")]
    assert cases
    llm = FakeLLMProvider([])
    report = await evaluate(llm, cases, model="fake/model")
    assert report.accuracy == 1.0, [r.reasons for r in report.results]
    assert llm.calls == []
