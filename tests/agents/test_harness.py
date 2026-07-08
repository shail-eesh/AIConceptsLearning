"""Tests for the agent harness: checkpoint/resume/crash-capture, HITL escalation, approvals.

These exercise the scaffolding AROUND the loop (ADR-008 §1/§4/§8): a crash mid-run persists
a resumable checkpoint; resume continues without repeating paid-for steps; a tool that
requires approval pauses the run in ESCALATED; the approval queue gates mock execution.
All offline (fake LLM + in-memory store).
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.agents.orchestrator.research import ResearchAgent
from portfoliopilot.agents.runtime.approvals import (
    ApprovalQueue,
    OrderDraft,
    default_approval_queue,
)
from portfoliopilot.agents.runtime.machine import RunState
from portfoliopilot.agents.runtime.store import InMemoryRunStore
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import (
    ToolContext,
    ToolPermissionError,
    ToolScope,
)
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


def _ctx() -> ToolContext:
    return ToolContext(
        portfolio_repo=InMemoryPortfolioRepository(),
        watchlist_repo=InMemoryWatchlistRepository(),
        quote_provider=FakeQuoteProvider(),
        owner="demo-user",
    )


class TestCheckpointResumeReplay:
    async def test_crash_persists_failed_checkpoint_then_resume_completes(self) -> None:
        store = InMemoryRunStore()

        # Leg 1: first tool succeeds (checkpointed), second tool CRASHES the process
        # (RuntimeError — not a taxonomy error, so it propagates like a real crash).
        async def crashing_execute(name: str, args: dict) -> str:
            if name == "search_news":
                raise RuntimeError("process died mid-tool")
            return json.dumps({"holdings": ["TCS"]})

        llm1 = FakeLLMProvider(
            [_call("1", "get_holdings", {}), _call("2", "search_news", {"ticker": "TCS"})]
        )
        agent1 = ResearchAgent(
            llm1, crashing_execute, tools=[], model="m", sleep=_no_sleep, run_store=store
        )
        with pytest.raises(RuntimeError):
            await agent1.run("run-x", "compare P&L with news")

        # The crash was captured: state FAILED, transcript persisted (the post-mortem).
        record = await store.load("run-x")
        assert record is not None
        assert record.state == RunState.FAILED.value
        assert record.termination_reason == "crash: unhandled exception"
        assert record.trajectory == ["get_holdings"]  # the paid-for step survived
        assert any(m.get("role") == "tool" for m in record.transcript)

        # Leg 2: a NEW agent instance (fresh process) resumes from the checkpoint. The
        # dangling search_news call is trimmed; the model re-plans and finishes.
        async def healthy_execute(name: str, args: dict) -> str:
            return json.dumps({"ok": name})

        llm2 = FakeLLMProvider([_final("TCS is up; news is positive.")])
        agent2 = ResearchAgent(
            llm2, healthy_execute, tools=[], model="m", sleep=_no_sleep, run_store=store
        )
        result = await agent2.resume("run-x")

        assert result.stopped_reason == "completed"
        assert result.final_text == "TCS is up; news is positive."
        # The resumed model saw the leg-1 context (system + user + first tool result) —
        # i.e. we continued, not restarted.
        resumed_convo = llm2.calls[0]["messages"]
        assert any(getattr(m, "role", None) == Role.TOOL for m in resumed_convo)  # type: ignore[union-attr]
        # Final checkpoint reflects completion (this record IS the replay view).
        final = await store.load("run-x")
        assert final is not None and final.state == RunState.DONE.value

    async def test_resume_without_store_or_checkpoint_rejected(self) -> None:
        async def execute(name: str, args: dict) -> str:
            return "{}"

        no_store = ResearchAgent(FakeLLMProvider([]), execute, tools=[], model="m")
        with pytest.raises(ValueError, match="requires a run_store"):
            await no_store.resume("nope")

        with_store = ResearchAgent(
            FakeLLMProvider([]), execute, tools=[], model="m", run_store=InMemoryRunStore()
        )
        with pytest.raises(ValueError, match="no checkpoint"):
            await with_store.resume("nope")


class TestEscalation:
    async def test_requires_approval_observation_escalates_run(self) -> None:
        store = InMemoryRunStore()

        async def execute(name: str, args: dict) -> str:
            return json.dumps({"status": "requires_approval", "approval_id": "ap-1"})

        llm = FakeLLMProvider(
            [_call("1", "place_order", {"ticker": "TCS", "side": "buy", "quantity": "5"})]
        )
        agent = ResearchAgent(llm, execute, tools=[], model="m", sleep=_no_sleep, run_store=store)
        result = await agent.run("run-esc", "buy 5 TCS")

        assert result.stopped_reason == "escalated"
        assert result.run is not None and result.run.state == RunState.ESCALATED
        # The paused run is checkpointed so it can continue after the human decides.
        record = await store.load("run-esc")
        assert record is not None and record.state == RunState.ESCALATED.value


class TestApprovals:
    def test_place_order_validates_then_queues(self) -> None:
        queue = ApprovalQueue()
        approval = queue.submit(OrderDraft(ticker="TCS", side="buy", quantity=Decimal("5")))
        assert approval.status == "pending"
        assert queue.pending() == [approval]

    def test_invalid_order_never_queued(self) -> None:
        # Deterministic gate: a bad quantity fails validation before anything is stored.
        with pytest.raises(ValidationError):
            OrderDraft(ticker="TCS", side="buy", quantity=Decimal("0"))

    def test_approve_executes_mock_and_is_one_shot(self) -> None:
        queue = ApprovalQueue()
        approval = queue.submit(OrderDraft(ticker="TCS", side="sell", quantity=Decimal("2")))
        decided = queue.decide(approval.approval_id, approve=True)
        assert decided.status == "approved"
        assert decided.receipt is not None and decided.receipt["status"] == "filled_mock"
        with pytest.raises(ValueError, match="already approved"):
            queue.decide(approval.approval_id, approve=False)

    def test_reject_never_executes(self) -> None:
        queue = ApprovalQueue()
        approval = queue.submit(OrderDraft(ticker="TCS", side="buy", quantity=Decimal("1")))
        decided = queue.decide(approval.approval_id, approve=False)
        assert decided.status == "rejected"
        assert decided.receipt is None


class TestPlaceOrderToolScoping:
    async def test_chat_cannot_reach_place_order(self) -> None:
        registry = build_default_registry()
        # Not even advertised to the chat model...
        assert "place_order" not in {s.name for s in registry.specs(CHAT_ALLOWED_SCOPES)}
        # ...and refused at invocation even if hallucinated (defense in depth).
        with pytest.raises(ToolPermissionError):
            await registry.invoke(
                "place_order",
                {"ticker": "TCS", "side": "buy", "quantity": "5"},
                _ctx(),
                allowed=CHAT_ALLOWED_SCOPES,
            )

    async def test_write_scope_queues_but_never_executes(self) -> None:
        registry = build_default_registry()
        result = await registry.invoke(
            "place_order",
            {"ticker": "tcs", "side": "buy", "quantity": "5"},
            _ctx(),
            allowed={ToolScope.PORTFOLIO_WRITE},
        )
        payload = json.loads(result)
        assert payload["status"] == "requires_approval"
        # The order sits in the shared queue awaiting a human — nothing executed.
        pending_ids = {a.approval_id for a in default_approval_queue.pending()}
        assert payload["approval_id"] in pending_ids
