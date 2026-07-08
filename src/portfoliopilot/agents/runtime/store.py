"""Run store — the persistence half of the agent harness (ADR-008 §1/§8).

CONCEPT: agent harness — checkpoint / resume / replay
(see docs/concepts/agent-harness-loop-engineering.md)

The *loop* decides what the agent does next; the *harness* is everything around the loop
that makes it survivable and inspectable. This module is the harness's memory: after every
observation the loop checkpoints its full state (transcript + trajectory + machine state)
to a `RunStore`, so a run that crashes mid-flight can be

  * **resumed** — reload the transcript and continue from the last checkpoint instead of
    re-paying for every step already taken, and
  * **replayed** — the persisted record IS the "replay this run" debug view (ADR-008 §8):
    every message and tool call, inspectable after the fact.

`InMemoryRunStore` keeps the logic testable; `PostgresRunStore` (adapters/db/runstore.py)
is what makes checkpoints actually survive a process crash.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class RunRecord:
    """A checkpoint of one agent run — everything needed to resume or replay it."""

    run_id: str
    agent: str  # which agent produced this run (e.g. "research")
    state: str  # RunState value at checkpoint time
    termination_reason: str | None = None
    # The serialized conversation (Message.model_dump(mode="json") per entry). This is the
    # resume payload: reload it and the loop continues where it left off.
    transcript: list[dict[str, Any]] = field(default_factory=list)
    trajectory: list[str] = field(default_factory=list)  # tool names, in call order


@runtime_checkable
class RunStore(Protocol):
    """Port: durable storage for agent-run checkpoints."""

    async def save(self, record: RunRecord) -> None:
        """Upsert the latest checkpoint for `record.run_id` (idempotent by run_id)."""
        ...

    async def load(self, run_id: str) -> RunRecord | None:
        """Return the latest checkpoint for a run, or None if unknown."""
        ...


class InMemoryRunStore:
    """Dict-backed run store for tests/dev. Implements `RunStore`.

    Process-local: fine for demonstrating the checkpoint/resume mechanics in tests, but a
    real crash kills it along with the process — Postgres is the production adapter.
    """

    def __init__(self) -> None:
        self._runs: dict[str, RunRecord] = {}

    async def save(self, record: RunRecord) -> None:
        # Store a shallow copy so later in-place mutation by the caller can't corrupt history.
        self._runs[record.run_id] = RunRecord(
            run_id=record.run_id,
            agent=record.agent,
            state=record.state,
            termination_reason=record.termination_reason,
            transcript=list(record.transcript),
            trajectory=list(record.trajectory),
        )

    async def load(self, run_id: str) -> RunRecord | None:
        return self._runs.get(run_id)
