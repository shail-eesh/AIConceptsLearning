"""Domain models + ports for news, materiality, and alerts (F5).

CONCEPT: event-driven autonomous agents (see docs/concepts/news-watcher-workflow.md)

Pure shapes for the news-watcher: a `Headline` pulled for a ticker, a `Materiality`
classification (LLM judgment), and an `Alert` published when something material is found.
Ports: `NewsProvider` (fetch headlines) and `EventBus` (publish/consume alerts).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict


class MaterialityCategory(StrEnum):
    EARNINGS = "earnings"
    MA = "m&a"
    REGULATORY = "regulatory"
    ROUTINE = "routine"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Headline(_Frozen):
    id: str  # stable id from the source (used for dedupe)
    ticker: str
    title: str
    url: str = ""
    published_at: datetime | None = None


class Materiality(_Frozen):
    category: MaterialityCategory
    is_material: bool


class Alert(_Frozen):
    ticker: str
    title: str
    category: MaterialityCategory
    url: str = ""


@runtime_checkable
class NewsProvider(Protocol):
    """Fetches recent headlines for tickers (real: RSS/news API; fake: canned)."""

    async def latest_headlines(self, tickers: Sequence[str]) -> list[Headline]: ...


@runtime_checkable
class EventBus(Protocol):
    """Publish/subscribe backbone (Kafka in prod; in-memory for dev/tests)."""

    async def publish(self, topic: str, key: str, value: dict[str, Any]) -> None: ...

    def consume(self, topic: str) -> AsyncIterator[dict[str, Any]]: ...
