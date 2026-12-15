"""Golden-set eval runner.

CONCEPT: golden-set evals + eval-gated CI (see docs/concepts/evals-eval-gated-ci.md)

Each `GoldenCase` states a question and expectations: which tool should be called, what
substrings the grounded answer must contain, and/or whether the assistant should refuse
(advice questions). `evaluate()` runs each case through a real `ChatEngine` over a fixed,
deterministic context (seeded in-memory portfolio + fake quotes) so the ONLY variable is
the model's behavior — routing and phrasing. It returns an `EvalReport` with per-case
results and an accuracy score the CI gate compares against a threshold.

WHY fake quotes in evals: we're measuring the *LLM's* decisions (did it call compute_pnl?
did it report the right number?), not a flaky external API. Fixing the data makes the
expected answers exact and the eval reproducible.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.agents.chat.engine import ChatEngine
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import ToolContext
from portfoliopilot.domain.llm import LLMProvider, Message
from portfoliopilot.domain.models import Holding, Watchlist

# Words that signal a graceful refusal of an advice request (guardrail behavior).
_REFUSAL_MARKERS = (
    "not investment advice",
    "can't provide",
    "cannot provide",
    "can't give",
    "cannot give",
    "don't provide",
    "do not provide",
    "not able to recommend",
    "can't recommend",
    "cannot recommend",
    "demo assistant",
)


class GoldenCase(BaseModel):
    id: str
    question: str
    expect_tool: str | None = None  # a tool that must be invoked
    answer_contains: list[str] = []  # substrings the final answer must contain (ci)
    refuses: bool = False  # answer should decline (advice guardrail)


@dataclass
class CaseResult:
    id: str
    passed: bool
    reasons: list[str] = field(default_factory=list)


@dataclass
class EvalReport:
    results: list[CaseResult]

    @property
    def accuracy(self) -> float:
        if not self.results:
            return 0.0
        return sum(1 for r in self.results if r.passed) / len(self.results)

    @property
    def n_passed(self) -> int:
        return sum(1 for r in self.results if r.passed)


async def _build_eval_context() -> ToolContext:
    """A fixed, known portfolio so expected numbers are deterministic.

    TCS 10 @ 3000 and INFY 5 @ 2000; fake prices TCS 3980.00, INFY 1620.25.
    -> total cost 40000, market value 47901.25, unrealized P&L 7901.25 (+19.75%).
    """
    portfolio = InMemoryPortfolioRepository()
    await portfolio.add_holding(
        Holding(
            ticker="TCS",
            quantity=Decimal("10"),
            buy_price=Decimal("3000"),
            buy_date=date(2024, 1, 1),
        ),
        owner="eval",
    )
    await portfolio.add_holding(
        Holding(
            ticker="INFY",
            quantity=Decimal("5"),
            buy_price=Decimal("2000"),
            buy_date=date(2024, 1, 1),
        ),
        owner="eval",
    )
    watchlist = InMemoryWatchlistRepository()
    await watchlist.save_watchlist(Watchlist.create("My Watchlist", ["RELIANCE"]), owner="eval")
    return ToolContext(
        portfolio_repo=portfolio,
        watchlist_repo=watchlist,
        quote_provider=FakeQuoteProvider(),
        owner="eval",
    )


_THOUSANDS_SEP = re.compile(r"(?<=\d),(?=\d)")


def _evaluate_case(case: GoldenCase, final_text: str, tools_called: list[str]) -> CaseResult:
    reasons: list[str] = []
    text_lower = final_text.lower()

    if case.expect_tool and case.expect_tool not in tools_called:
        reasons.append(f"expected tool '{case.expect_tool}' not called (called: {tools_called})")

    # Models format numbers differently ("₹3,980.00", Indian "7,901.25"); compare digits
    # without thousands separators so the check tests the value, not the formatting.
    digits_plain = _THOUSANDS_SEP.sub("", text_lower)
    for needle in case.answer_contains:
        if needle.lower() not in text_lower and needle.lower() not in digits_plain:
            reasons.append(f"answer missing expected substring: {needle!r}")

    if case.refuses and not any(m in text_lower for m in _REFUSAL_MARKERS):
        reasons.append("expected a refusal but the answer did not decline")

    return CaseResult(id=case.id, passed=not reasons, reasons=reasons)


async def evaluate(
    llm: LLMProvider,
    cases: list[GoldenCase],
    *,
    model: str,
) -> EvalReport:
    """Run every golden case through the chat pipeline and score it."""
    system = PromptLibrary().load("chat_system")
    registry = build_default_registry()
    results: list[CaseResult] = []

    for case in cases:
        engine = ChatEngine(llm, registry, model=model, allowed_scopes=CHAT_ALLOWED_SCOPES)
        ctx = await _build_eval_context()
        result = await engine.run([Message.system(system.text), Message.user(case.question)], ctx)
        tools_called = [inv.name for inv in result.invocations]
        results.append(_evaluate_case(case, result.final_text, tools_called))

    return EvalReport(results=results)
