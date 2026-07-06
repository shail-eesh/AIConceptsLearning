"""Idempotency keys + dedupe (ADR-008 §4).

CONCEPT: idempotency & safe side-effects (see docs/concepts/agent-runtime-adr008.md)

Every agent action carries an idempotency key (run_id + step). Consumers dedupe on it, so a
retry or a Kafka replay never double-alerts or double-writes. This is what makes the
event-driven pipelines safe to replay (a deliberate payoff of the design). Also underpins the
excessive-agency control: side effects are keyed and validated, never fired blindly.
"""

from __future__ import annotations


def idempotency_key(run_id: str, step: int | str) -> str:
    """Stable key for one action within a run."""
    return f"{run_id}:{step}"


class IdempotencyGuard:
    """Remembers processed keys so retries/replays are no-ops.

    In production this is Redis/Kafka-consumer state; here an in-memory set makes the
    dedupe logic testable. `seen` returns True if the key was already processed.
    """

    def __init__(self) -> None:
        self._seen: set[str] = set()

    def seen(self, key: str) -> bool:
        """Return True if `key` was already processed; otherwise record it and return False."""
        if key in self._seen:
            return True
        self._seen.add(key)
        return False
