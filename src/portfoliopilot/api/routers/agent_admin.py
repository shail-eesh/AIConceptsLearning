"""Agent-harness admin endpoints: HITL approvals + the run replay view.

CONCEPT: agent harness (see docs/concepts/agent-harness-loop-engineering.md)

  * `GET /v1/approvals` + `POST /v1/approvals/{id}` — the "approval UI" ADR-008 §4 promises:
    a human reviews what an agent queued and approves/rejects it. Only approval triggers the
    (mock) execution.
  * `GET /v1/agent-runs/{run_id}` — the "replay this run" debug view (ADR-008 §8): the full
    persisted transcript, trajectory, and termination reason of any checkpointed run.

Kept viewer-accessible for the demo; a real deployment would gate these behind the admin
scope (`require_scope(SCOPE_ADMIN)` is already available in api/security.py).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from portfoliopilot.adapters.db.runstore import PostgresRunStore
from portfoliopilot.agents.runtime.approvals import default_approval_queue
from portfoliopilot.api.dependencies import enforce_rate_limit

router = APIRouter(tags=["agent-admin"], dependencies=[Depends(enforce_rate_limit)])


class Decision(BaseModel):
    approve: bool


@router.get("/v1/approvals")
async def list_pending_approvals() -> list[dict[str, Any]]:
    """Everything currently awaiting a human decision."""
    return [
        {"approval_id": a.approval_id, "order": a.order, "status": a.status}
        for a in default_approval_queue.pending()
    ]


@router.post("/v1/approvals/{approval_id}")
async def decide_approval(approval_id: str, decision: Decision) -> dict[str, Any]:
    """Record the human decision. Approval triggers the mock execution (and only then)."""
    try:
        approval = default_approval_queue.decide(approval_id, approve=decision.approve)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown approval id") from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return {
        "approval_id": approval.approval_id,
        "status": approval.status,
        "receipt": approval.receipt,
    }


@router.get("/v1/agent-runs/{run_id}")
async def replay_run(run_id: str, request: Request) -> dict[str, Any]:
    """Replay view: the persisted checkpoint of an agent run (transcript + trajectory)."""
    store = PostgresRunStore(request.app.state.session_factory)
    record = await store.load(run_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No checkpoint for that run id")
    return {
        "run_id": record.run_id,
        "agent": record.agent,
        "state": record.state,
        "termination_reason": record.termination_reason,
        "trajectory": record.trajectory,
        "transcript": record.transcript,
    }
