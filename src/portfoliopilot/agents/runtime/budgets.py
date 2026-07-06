"""Four independent budgets (ADR-008 §2) — no unbounded autonomy.

CONCEPT: bounded autonomy (see docs/concepts/agent-runtime-adr008.md)

Every agent run carries four budgets; whichever trips first ends the run:
  1. max iterations       — hard cap on loop turns
  2. max cost (USD)        — token spend ceiling
  3. wall-clock timeout    — real-time ceiling
  4. stall / progress check — if the last N steps produced no new information (same tool+args
     or repeated observations), the run is declared stalled

On exhaustion the agent returns partial results WITH an explanation — never a silent hang.
`BudgetTracker` is deterministic and unit-testable (a clock is injected).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum


class BudgetStatus(Enum):
    OK = "ok"
    MAX_ITERATIONS = "max_iterations"
    MAX_COST = "max_cost"
    TIMEOUT = "timeout"
    STALLED = "stalled"


@dataclass(frozen=True)
class Budgets:
    max_iterations: int = 8
    max_cost_usd: Decimal = Decimal("0.50")
    wall_clock_seconds: float = 30.0
    # Declare a stall if the last `stall_window` step signatures are identical.
    stall_window: int = 3


@dataclass
class BudgetTracker:
    budgets: Budgets
    clock: Callable[[], float] = time.monotonic
    _iterations: int = 0
    _cost: Decimal = field(default_factory=lambda: Decimal("0"))
    _start: float = field(default=0.0)
    _started: bool = False
    _signatures: list[str] = field(default_factory=list)

    def start(self) -> None:
        self._start = self.clock()
        self._started = True

    def record_step(self, *, cost_usd: Decimal, signature: str) -> None:
        """Record one loop turn: bump iteration, add cost, remember the step signature.

        `signature` is a stable string for stall detection (e.g. "tool:args" or an
        observation hash). Identical repeats within the window mean "no new information".
        """
        self._iterations += 1
        self._cost += cost_usd
        self._signatures.append(signature)

    def check(self) -> BudgetStatus:
        """Return the first budget that has tripped, or OK."""
        if self._iterations >= self.budgets.max_iterations:
            return BudgetStatus.MAX_ITERATIONS
        if self._cost >= self.budgets.max_cost_usd:
            return BudgetStatus.MAX_COST
        if self._started and (self.clock() - self._start) >= self.budgets.wall_clock_seconds:
            return BudgetStatus.TIMEOUT
        if self._is_stalled():
            return BudgetStatus.STALLED
        return BudgetStatus.OK

    def _is_stalled(self) -> bool:
        window = self.budgets.stall_window
        if len(self._signatures) < window:
            return False
        recent = self._signatures[-window:]
        return len(set(recent)) == 1  # identical step repeated `window` times

    @property
    def iterations(self) -> int:
        return self._iterations

    @property
    def cost_usd(self) -> Decimal:
        return self._cost
