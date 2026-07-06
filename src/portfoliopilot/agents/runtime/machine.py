"""Agent run as a persisted state machine (ADR-008 §1).

CONCEPT: agent-as-state-machine (see docs/concepts/agent-runtime-adr008.md)

Every run moves through explicit states — PLANNING → ACTING → OBSERVING → (loop) →
DONE/FAILED/ESCALATED — and each transition is recorded (and, in production, emitted as a
Kafka event). WHY a state machine, not a while-loop: it's resumable after a crash
(checkpoint = last state), fully replayable for debugging, and auditable. The extra code
over a while-loop is the point — the while-loop is exactly what fails silently in production.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class RunState(Enum):
    PLANNING = "planning"
    ACTING = "acting"
    OBSERVING = "observing"
    DONE = "done"
    FAILED = "failed"
    ESCALATED = "escalated"  # handed to human-in-the-loop (ADR-008 §4)


_TERMINAL = {RunState.DONE, RunState.FAILED, RunState.ESCALATED}

# Allowed transitions — an invalid transition is a bug, caught immediately.
_ALLOWED: dict[RunState, set[RunState]] = {
    RunState.PLANNING: {RunState.ACTING, RunState.DONE, RunState.FAILED, RunState.ESCALATED},
    RunState.ACTING: {RunState.OBSERVING, RunState.FAILED, RunState.ESCALATED},
    RunState.OBSERVING: {RunState.PLANNING, RunState.DONE, RunState.FAILED, RunState.ESCALATED},
}


@dataclass(frozen=True)
class Transition:
    from_state: RunState
    to_state: RunState
    reason: str
    at: datetime


class InvalidTransitionError(Exception):
    """Raised on an illegal state transition (a programming error)."""


@dataclass
class AgentRun:
    """A single agent run: its current state + the full transition history.

    `on_transition` is an optional sink (e.g. publish to Kafka `agent.runs.events`) so the run
    is observable/replayable. Kept optional so the runtime is testable without a broker.
    """

    run_id: str
    state: RunState = RunState.PLANNING
    transitions: list[Transition] = field(default_factory=list)
    termination_reason: str | None = None
    on_transition: Callable[[Transition], None] | None = None

    def transition_to(self, to_state: RunState, reason: str) -> None:
        if to_state not in _ALLOWED.get(self.state, set()):
            raise InvalidTransitionError(f"{self.state.value} -> {to_state.value}")
        transition = Transition(self.state, to_state, reason, datetime.now(UTC))
        self.state = to_state
        self.transitions.append(transition)
        if to_state in _TERMINAL:
            self.termination_reason = reason
        if self.on_transition is not None:
            self.on_transition(transition)

    @property
    def is_terminal(self) -> bool:
        return self.state in _TERMINAL
