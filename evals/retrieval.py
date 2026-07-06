"""Retrieval-quality measurement: recall@k (and the ADR-007 before/after harness).

CONCEPT: retrieval metrics (see docs/concepts/contextual-retrieval.md)

`recall_at_k` is the pure metric: of the chunks we *should* find for a query, what fraction
appear in the top-k retrieved? Averaged over a labeled set, that's recall@k — the standard
retrieval-quality number. ADR-007 promises a *measured* improvement from contextual chunks;
`measure_recall` runs a labeled set through a searcher so the before/after (contextual on vs
off) can be charted on the public dashboard. The metric itself is unit-tested; the live
before/after needs a DB + real embeddings.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


def recall_at_k(retrieved: Sequence[str], relevant: Sequence[str], k: int) -> float:
    """Fraction of `relevant` items present in the top-`k` of `retrieved`.

    Items are compared by identity string (e.g. a chunk key or document title). Returns 1.0
    if every relevant item is in the top-k, 0.0 if none are.
    """
    if not relevant:
        return 1.0  # nothing to find → trivially satisfied
    top = set(retrieved[:k])
    hits = sum(1 for r in relevant if r in top)
    return hits / len(relevant)


@dataclass
class LabeledQuery:
    query: str
    ticker: str | None
    relevant: list[str]  # substrings that must appear in a retrieved chunk to count as a hit


def hit_keys(retrieved_texts: Sequence[str], relevant_substrings: Sequence[str]) -> list[str]:
    """Map retrieved chunk texts to the relevant labels they satisfy (for recall_at_k)."""
    keys: list[str] = []
    for text in retrieved_texts:
        for needle in relevant_substrings:
            if needle.lower() in text.lower():
                keys.append(needle)
    return keys
