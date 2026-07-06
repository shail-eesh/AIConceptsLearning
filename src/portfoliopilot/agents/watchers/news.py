"""News-watcher workflow agent (F5).

CONCEPT: workflow-vs-agent + LLM-as-classifier (see docs/concepts/news-watcher-workflow.md)

A **workflow** (ADR-008): a FIXED pipeline where the LLM only does one judgment step
(materiality). Everything else — pulling, deduping, publishing — is deterministic code:
  pull headlines → dedupe (idempotency) → classify materiality (LLM) → publish material alerts.

Why a workflow, not a true agent loop: the path never varies, so an LLM-directed loop would
be needless cost/risk. It still runs on the ADR-008 primitives — a bounded state machine, a
cost budget, and idempotency keys so a re-run (or Kafka replay) never double-alerts.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from portfoliopilot.agents.runtime.budgets import Budgets, BudgetStatus, BudgetTracker
from portfoliopilot.agents.runtime.idempotency import IdempotencyGuard, idempotency_key
from portfoliopilot.agents.runtime.machine import AgentRun, RunState
from portfoliopilot.agents.watchers.materiality import classify_materiality
from portfoliopilot.domain.llm import LLMProvider
from portfoliopilot.domain.news import Alert, EventBus, Headline, NewsProvider

_ALERTS_TOPIC = "alerts"


@dataclass
class WatchResult:
    run_id: str
    n_headlines: int
    n_alerts: int
    stopped_reason: str
    cost_usd: Decimal


def _dedupe_key(run_id: str, headline: Headline) -> str:
    # Stable per-headline key so the same story never alerts twice (idempotency, ADR-008 §4).
    digest = hashlib.sha1(f"{headline.ticker}:{headline.id}".encode()).hexdigest()[:12]
    return idempotency_key(run_id, digest)


class NewsWatcher:
    def __init__(
        self,
        news: NewsProvider,
        llm: LLMProvider,
        bus: EventBus,
        *,
        model: str,
        budgets: Budgets | None = None,
    ) -> None:
        self._news = news
        self._llm = llm
        self._bus = bus
        self._model = model
        self._budgets = budgets or Budgets(max_iterations=100, max_cost_usd=Decimal("5"))

    async def run(self, run_id: str, tickers: Sequence[str]) -> WatchResult:
        run = AgentRun(run_id=run_id)
        tracker = BudgetTracker(self._budgets)
        tracker.start()
        guard = IdempotencyGuard()
        n_alerts = 0
        stopped = "completed"

        run.transition_to(RunState.ACTING, "pull headlines")
        headlines = await self._news.latest_headlines(tickers)
        run.transition_to(RunState.OBSERVING, f"{len(headlines)} headlines")

        for headline in headlines:
            # Budget gate before each unit of work (bounded, ADR-008 §2).
            status = tracker.check()
            if status != BudgetStatus.OK:
                stopped = status.value
                break

            # Dedupe: skip headlines already processed in this run (or a replay).
            if guard.seen(_dedupe_key(run_id, headline)):
                continue

            run.transition_to(RunState.PLANNING, "classify")
            run.transition_to(RunState.ACTING, "classify")
            materiality = await classify_materiality(self._llm, self._model, headline)
            # The LLM cost would come from usage; classifier is small — approximate as tiny.
            tracker.record_step(cost_usd=Decimal("0.0001"), signature=f"classify:{headline.id}")
            run.transition_to(RunState.OBSERVING, materiality.category.value)

            if materiality.is_material:
                alert = Alert(
                    ticker=headline.ticker,
                    title=headline.title,
                    category=materiality.category,
                    url=headline.url,
                )
                # Idempotent publish key = per-headline, so replays don't double-alert.
                await self._bus.publish(
                    _ALERTS_TOPIC, _dedupe_key(run_id, headline), alert.model_dump()
                )
                n_alerts += 1

        run.transition_to(RunState.DONE, stopped)
        return WatchResult(
            run_id=run_id,
            n_headlines=len(headlines),
            n_alerts=n_alerts,
            stopped_reason=stopped,
            cost_usd=tracker.cost_usd,
        )
