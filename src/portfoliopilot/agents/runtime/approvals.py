"""Human-in-the-loop approvals (ADR-008 §4) — the mock `place_order` flow.

CONCEPT: human-in-the-loop escalation
(see docs/concepts/agent-harness-loop-engineering.md)

ADR-008 §4: "Any hypothetical high-impact action class requires human-in-the-loop approval;
the demo shows this with a mock 'place order' tool that ALWAYS routes to an approval UI."
This module is that pattern:

  * An agent (or the model) may *request* an order, but the tool never executes it — it
    submits a `PendingApproval` and returns `{"status": "requires_approval", ...}`.
  * The research agent's harness recognizes that marker and transitions the run to
    **ESCALATED** (the state exists for exactly this) — the run pauses for a human.
  * A human decides via the API (`POST /v1/approvals/{id}`). Only *then* does the
    (mock) execution happen — and the order itself was already validated deterministically
    by Pydantic at submission (hard rule #5: no LLM decision mutates state unvalidated).

The queue is in-memory (a demo; Redis/Postgres is the production store) and a module-level
singleton so the tool handler and the API share one queue without threading it through
every constructor — a documented convenience, not a pattern to scale.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class OrderDraft(BaseModel):
    """The deterministic validation gate: an invalid order can't even be *queued*."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ticker: str = Field(min_length=1, max_length=20)
    side: Literal["buy", "sell"]
    quantity: Decimal = Field(gt=0)


@dataclass
class PendingApproval:
    approval_id: str
    order: dict[str, Any]
    status: str = "pending"  # pending | approved | rejected
    receipt: dict[str, Any] | None = None  # mock execution receipt, set on approval


class ApprovalQueue:
    """Holds actions awaiting a human decision. In-memory demo store."""

    def __init__(self) -> None:
        self._items: dict[str, PendingApproval] = {}

    def submit(self, order: OrderDraft) -> PendingApproval:
        """Queue a validated order for human review. Returns the pending item."""
        approval = PendingApproval(
            approval_id=uuid.uuid4().hex[:12],
            order=order.model_dump(mode="json"),
        )
        self._items[approval.approval_id] = approval
        return approval

    def pending(self) -> list[PendingApproval]:
        return [a for a in self._items.values() if a.status == "pending"]

    def get(self, approval_id: str) -> PendingApproval | None:
        return self._items.get(approval_id)

    def decide(self, approval_id: str, *, approve: bool) -> PendingApproval:
        """Record the human decision; mock-execute on approval.

        Raises KeyError for an unknown id and ValueError if already decided — a decision
        is a one-shot state transition, same discipline as the run state machine.
        """
        approval = self._items.get(approval_id)
        if approval is None:
            raise KeyError(approval_id)
        if approval.status != "pending":
            raise ValueError(f"approval {approval_id} already {approval.status}")
        if approve:
            approval.status = "approved"
            # Mock execution: no real broker exists (project hard rule #10). The receipt
            # demonstrates where the real, idempotency-keyed side effect would happen.
            approval.receipt = {"status": "filled_mock", "order": approval.order}
        else:
            approval.status = "rejected"
        return approval


# Shared demo queue: the place_order tool submits here; the approvals API decides here.
default_approval_queue = ApprovalQueue()
