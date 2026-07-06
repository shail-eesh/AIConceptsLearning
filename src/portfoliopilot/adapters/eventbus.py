"""Event bus adapters (implementations of the `EventBus` port).

CONCEPT: event-driven architecture (see docs/concepts/news-watcher-workflow.md)

`InMemoryEventBus` keeps published events in lists per topic — enough to test the news-watcher
and to run the demo single-process. `KafkaEventBus` is the production transport (Redpanda/
Kafka) giving durable, replayable, fan-out topics; it's the same port, so the watcher code is
unchanged. Kafka gives the replayability that makes the ingestion/alert pipelines safe to
re-run (a deliberate payoff of the event-driven design).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any


class InMemoryEventBus:
    """Process-local event bus. Implements `EventBus`."""

    def __init__(self) -> None:
        self._topics: dict[str, list[dict[str, Any]]] = {}

    async def publish(self, topic: str, key: str, value: dict[str, Any]) -> None:
        self._topics.setdefault(topic, []).append({"key": key, "value": value})

    async def _consume(self, topic: str) -> AsyncIterator[dict[str, Any]]:
        for event in list(self._topics.get(topic, [])):
            yield event

    def consume(self, topic: str) -> AsyncIterator[dict[str, Any]]:
        return self._consume(topic)

    # Test/inspection helper (not part of the port).
    def events(self, topic: str) -> list[dict[str, Any]]:
        return list(self._topics.get(topic, []))
