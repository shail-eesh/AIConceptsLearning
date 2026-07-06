"""Tests for the ADR-008 agent runtime primitives (all deterministic, offline)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from portfoliopilot.agents.runtime.budgets import Budgets, BudgetStatus, BudgetTracker
from portfoliopilot.agents.runtime.errors import (
    POLICIES,
    FailureClass,
    policy_for,
)
from portfoliopilot.agents.runtime.idempotency import IdempotencyGuard, idempotency_key
from portfoliopilot.agents.runtime.machine import (
    AgentRun,
    InvalidTransitionError,
    RunState,
    Transition,
)


class TestBudgets:
    def test_max_iterations_trips(self) -> None:
        tracker = BudgetTracker(Budgets(max_iterations=2))
        tracker.start()
        tracker.record_step(cost_usd=Decimal("0"), signature="a")
        assert tracker.check() == BudgetStatus.OK
        tracker.record_step(cost_usd=Decimal("0"), signature="b")
        assert tracker.check() == BudgetStatus.MAX_ITERATIONS

    def test_max_cost_trips(self) -> None:
        tracker = BudgetTracker(Budgets(max_iterations=100, max_cost_usd=Decimal("0.01")))
        tracker.start()
        tracker.record_step(cost_usd=Decimal("0.02"), signature="a")
        assert tracker.check() == BudgetStatus.MAX_COST

    def test_wall_clock_trips_with_injected_clock(self) -> None:
        now = [0.0]
        tracker = BudgetTracker(
            Budgets(max_iterations=100, wall_clock_seconds=5.0), clock=lambda: now[0]
        )
        tracker.start()
        now[0] = 6.0  # advance the injected clock past the timeout
        assert tracker.check() == BudgetStatus.TIMEOUT

    def test_stall_detection(self) -> None:
        tracker = BudgetTracker(Budgets(max_iterations=100, stall_window=3))
        tracker.start()
        for _ in range(3):
            tracker.record_step(cost_usd=Decimal("0"), signature="get_holdings:{}")
        assert tracker.check() == BudgetStatus.STALLED

    def test_no_stall_when_progressing(self) -> None:
        tracker = BudgetTracker(Budgets(max_iterations=100, stall_window=3))
        tracker.start()
        for sig in ("a", "b", "c"):
            tracker.record_step(cost_usd=Decimal("0"), signature=sig)
        assert tracker.check() == BudgetStatus.OK


class TestFailureTaxonomy:
    def test_every_class_has_a_policy(self) -> None:
        for cls in FailureClass:
            assert cls in POLICIES

    def test_permanent_errors_feed_llm_no_retry(self) -> None:
        policy = policy_for(FailureClass.PERMANENT)
        assert policy.max_attempts == 0
        assert policy.feed_to_llm is True

    def test_transient_retries_with_backoff(self) -> None:
        policy = policy_for(FailureClass.TRANSIENT)
        assert policy.max_attempts == 3
        assert policy.backoff(0) < policy.backoff(1) < policy.backoff(2)  # exponential

    def test_guardrail_and_budget_no_retry(self) -> None:
        assert policy_for(FailureClass.GUARDRAIL).max_attempts == 0
        assert policy_for(FailureClass.BUDGET).max_attempts == 0


class TestStateMachine:
    def test_happy_path_transitions(self) -> None:
        run = AgentRun(run_id="r1")
        run.transition_to(RunState.ACTING, "call tool")
        run.transition_to(RunState.OBSERVING, "got result")
        run.transition_to(RunState.DONE, "goal met")
        assert run.is_terminal
        assert run.termination_reason == "goal met"
        assert [t.to_state for t in run.transitions][-1] == RunState.DONE

    def test_invalid_transition_rejected(self) -> None:
        run = AgentRun(run_id="r1")  # PLANNING
        with pytest.raises(InvalidTransitionError):
            run.transition_to(RunState.OBSERVING, "skip acting")  # not allowed from PLANNING

    def test_transitions_are_emitted(self) -> None:
        seen: list[Transition] = []
        run = AgentRun(run_id="r1", on_transition=seen.append)
        run.transition_to(RunState.ACTING, "go")
        assert seen and seen[0].to_state == RunState.ACTING


class TestIdempotency:
    def test_key_format(self) -> None:
        assert idempotency_key("run-1", 3) == "run-1:3"

    def test_guard_dedupes(self) -> None:
        guard = IdempotencyGuard()
        key = idempotency_key("run-1", 1)
        assert guard.seen(key) is False  # first time
        assert guard.seen(key) is True  # replay/retry is a no-op
