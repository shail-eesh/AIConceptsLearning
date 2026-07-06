"""Semantic cache — cosine-match an incoming query against recent Q&A (ADR-003).

CONCEPT: semantic caching (see docs/concepts/guardrails-semantic-cache.md)

Embed the incoming query, cosine-match it against recently answered queries, and if the best
match is above a threshold, serve the cached answer (~100ms instead of a full pipeline). Big
win for demos and repeated/similar questions. Staleness is managed with an **epoch** (bump it
when underlying data changes → old entries are invalid) and a **TTL** (news answers expire
fast). This in-memory version makes the logic testable; Redis is the production store.

WHY not cache everything: portfolio-specific answers must never be served across users, and
volatile data (news) needs a short TTL — the epoch + TTL + per-scope key encode that policy.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass
class _Entry:
    embedding: list[float]
    answer: str
    epoch: int
    expires_at: float


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class InMemorySemanticCache:
    """Cosine-similarity cache over recent query embeddings."""

    def __init__(
        self,
        *,
        threshold: float = 0.95,
        ttl_seconds: float = 900.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = threshold
        self._ttl = ttl_seconds
        self._clock = clock
        self._entries: list[_Entry] = []

    def get(self, query_embedding: Sequence[float], *, epoch: int) -> str | None:
        """Return a cached answer for a sufficiently similar, non-stale query, else None."""
        now = self._clock()
        best_answer: str | None = None
        best_score = self._threshold
        for entry in self._entries:
            if entry.epoch != epoch or entry.expires_at <= now:
                continue  # stale (epoch bumped) or expired (TTL)
            score = _cosine(query_embedding, entry.embedding)
            if score >= best_score:
                best_score = score
                best_answer = entry.answer
        return best_answer

    def put(self, query_embedding: Sequence[float], answer: str, *, epoch: int) -> None:
        self._entries.append(
            _Entry(
                embedding=list(query_embedding),
                answer=answer,
                epoch=epoch,
                expires_at=self._clock() + self._ttl,
            )
        )
