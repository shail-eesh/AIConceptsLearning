"""Postgres-backed agent run store (the durable half of the harness).

CONCEPT: agent harness — checkpoint / resume / replay. This adapter is what turns the
in-memory state machine into ADR-008 §1's promise ("resumable after crash, fully
replayable"): every checkpoint is upserted into the `agent_runs` table, so a run survives
the process that started it. The replay endpoint (GET /v1/agent-runs/{id}) reads from here.
"""

from __future__ import annotations

import json
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from portfoliopilot.agents.runtime.store import RunRecord


class PostgresRunStore:
    """Durable run checkpoints in Postgres. Implements `RunStore`."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = session_factory

    async def save(self, record: RunRecord) -> None:
        async with self._factory() as session:
            await session.execute(
                text(
                    "INSERT INTO agent_runs (run_id, agent, state, termination_reason, "
                    "transcript, trajectory, updated_at) "
                    "VALUES (:run_id, :agent, :state, :reason, :transcript, :trajectory, now()) "
                    "ON CONFLICT (run_id) DO UPDATE SET "
                    "state = EXCLUDED.state, termination_reason = EXCLUDED.termination_reason, "
                    "transcript = EXCLUDED.transcript, trajectory = EXCLUDED.trajectory, "
                    "updated_at = now()"
                ),
                {
                    "run_id": record.run_id,
                    "agent": record.agent,
                    "state": record.state,
                    "reason": record.termination_reason,
                    "transcript": json.dumps(record.transcript),
                    "trajectory": json.dumps(record.trajectory),
                },
            )
            await session.commit()

    async def load(self, run_id: str) -> RunRecord | None:
        async with self._factory() as session:
            row = (
                (
                    await session.execute(
                        text(
                            "SELECT run_id, agent, state, termination_reason, transcript, "
                            "trajectory FROM agent_runs WHERE run_id = :run_id"
                        ),
                        {"run_id": run_id},
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        return RunRecord(
            run_id=row["run_id"],
            agent=row["agent"],
            state=row["state"],
            termination_reason=row["termination_reason"],
            transcript=cast("list[dict[str, Any]]", _loads(row["transcript"])),
            trajectory=cast("list[str]", _loads(row["trajectory"])),
        )


def _loads(value: object) -> list[object]:
    """JSONB may come back as str (raw asyncpg) or already-decoded list — handle both."""
    if isinstance(value, str):
        parsed: list[object] = json.loads(value)
        return parsed
    if isinstance(value, list):
        return value
    return []
