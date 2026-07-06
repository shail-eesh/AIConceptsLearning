"""Tool-failure taxonomy (ADR-008 §3).

CONCEPT: tool-failure taxonomy (see docs/concepts/agent-runtime-adr008.md)

The core design idea: classify every tool failure, because different classes need different
handling — and, critically, some errors the **LLM should see and reason about** while others
the **runtime must handle**. Most tutorial agents get this wrong with a blanket try/except.

| Class            | Example                    | Policy                                          |
|------------------|----------------------------|-------------------------------------------------|
| Transient        | network timeout, 429       | retry w/ backoff+jitter (max 3); circuit breaker |
| Permanent        | 404, invalid ticker        | no retry — feed back to the LLM as an observation |
| ModelOutput      | invalid JSON/schema        | bounded repair (max 2), then fallback           |
| Guardrail        | advice request, injection  | refuse gracefully, log, no retry                |
| Budget/System    | cost cap, circuit open     | degrade (smaller model / cache-only), notify    |
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FailureClass(Enum):
    TRANSIENT = "transient"
    PERMANENT = "permanent"
    MODEL_OUTPUT = "model_output"
    GUARDRAIL = "guardrail"
    BUDGET = "budget"


@dataclass(frozen=True)
class RetryPolicy:
    """How (and whether) to retry a class of failure."""

    max_attempts: int
    base_delay_seconds: float = 0.5
    # Whether the error text should be fed back to the LLM as an observation to re-plan.
    feed_to_llm: bool = False

    def backoff(self, attempt: int) -> float:
        """Exponential backoff for `attempt` (0-based). Jitter is added by the caller."""
        return float(self.base_delay_seconds * (2**attempt))


# Policy per class — the single source of truth for "what do we do when this happens".
POLICIES: dict[FailureClass, RetryPolicy] = {
    FailureClass.TRANSIENT: RetryPolicy(max_attempts=3, base_delay_seconds=0.5),
    FailureClass.PERMANENT: RetryPolicy(max_attempts=0, feed_to_llm=True),
    FailureClass.MODEL_OUTPUT: RetryPolicy(max_attempts=2, feed_to_llm=True),
    FailureClass.GUARDRAIL: RetryPolicy(max_attempts=0),
    FailureClass.BUDGET: RetryPolicy(max_attempts=0),
}


class AgentToolError(Exception):
    """A tool failure carrying its taxonomy class (so the runtime can apply the policy)."""

    def __init__(self, message: str, failure_class: FailureClass) -> None:
        super().__init__(message)
        self.failure_class = failure_class


def policy_for(failure_class: FailureClass) -> RetryPolicy:
    return POLICIES[failure_class]
