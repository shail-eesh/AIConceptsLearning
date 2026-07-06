"""Rerankers (implementations of the `Reranker` port).

CONCEPT: cross-encoder reranking (see docs/concepts/hybrid-retrieval-rerank.md)

Reranking takes the top-N candidates from hybrid search and reorders them by relevance to
the query, keeping the best K (ADR-003: rerank top-20 → top-5 for a big precision gain at
~100-200ms). Production uses a **cross-encoder** (or a hosted rerank API like Cohere) that
reads the (query, chunk) pair jointly — more accurate than the bi-encoder embeddings used for
first-stage retrieval, but too slow to run over the whole corpus, hence the two stages.

`LexicalReranker` is a deterministic, no-key stand-in that scores by query/chunk token
overlap — enough to test the pipeline offline and to demonstrate the two-stage design. The
cross-encoder/API adapter is the documented drop-in behind the same port.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from portfoliopilot.domain.rag import RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


class LexicalReranker:
    """Deterministic overlap reranker. Implements `Reranker`."""

    async def rerank(
        self, query: str, chunks: Sequence[RetrievedChunk], *, top_k: int
    ) -> list[RetrievedChunk]:
        q = _tokens(query)
        if not q:
            return list(chunks[:top_k])

        def overlap(chunk: RetrievedChunk) -> float:
            c = _tokens(chunk.text)
            return len(q & c) / len(q)  # fraction of query terms present in the chunk

        ranked = sorted(chunks, key=overlap, reverse=True)
        # Re-stamp score with the rerank overlap so downstream can threshold on it.
        return [c.model_copy(update={"score": overlap(c)}) for c in ranked[:top_k]]
