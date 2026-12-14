"""Rerankers (implementations of the `Reranker` port).

CONCEPT: cross-encoder reranking (see docs/concepts/hybrid-retrieval-rerank.md)

Reranking takes the top-N candidates from hybrid search and reorders them by relevance to
the query, keeping the best K (ADR-003: rerank top-20 → top-5 for a big precision gain at
~100-200ms). Production uses a **cross-encoder** (or a hosted rerank API like Cohere) that
reads the (query, chunk) pair jointly — more accurate than the bi-encoder embeddings used for
first-stage retrieval, but too slow to run over the whole corpus, hence the two stages.

`LexicalReranker` is a deterministic, no-key stand-in that scores candidates BM25-style
(content words, IDF over the candidate set, saturated term frequency) — enough to run the
pipeline offline and to demonstrate the two-stage design. The
cross-encoder/API adapter is the documented drop-in behind the same port.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence

from portfoliopilot.domain.rag import RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")
# Kept as one string for readability; split once at import.
_STOPWORD_TEXT = (
    "a an and are as at be by did do does for from had has have how i in is it its me my "
    "of on or say said says tell than that the their them there these they this to was "
    "were what when where which who why will with about any mention mentioned"
)
_STOPWORDS = frozenset(_STOPWORD_TEXT.split())
_K1 = 1.2  # BM25 term-frequency saturation: the 3rd mention of a word adds less than the 1st


def _terms(text: str) -> list[str]:
    """Lowercase content words with a crude plural fold ("risks" ~ "risk")."""
    return [
        w.removesuffix("s") if len(w) > 3 else w
        for w in _TOKEN_RE.findall(text.lower())
        if w not in _STOPWORDS
    ]


class LexicalReranker:
    """Deterministic BM25-style reranker over the candidate set. Implements `Reranker`.

    Scores each candidate by the query's content words, weighting rare terms higher (IDF over
    the candidates) and saturating repeats (BM25's k1). Ties keep the incoming (fused) order,
    so first-stage evidence still breaks them. A cross-encoder replaces this in production.
    """

    async def rerank(
        self, query: str, chunks: Sequence[RetrievedChunk], *, top_k: int
    ) -> list[RetrievedChunk]:
        q = set(_terms(query))
        if not q or not chunks:
            return list(chunks[:top_k])
        bags = [Counter(_terms(c.text)) for c in chunks]
        n = len(bags)
        idf = {t: math.log(1 + n / df) for t in q if (df := sum(t in b for b in bags))}

        def score(i: int) -> float:
            bag = bags[i]
            return sum(w * bag[t] * (_K1 + 1) / (bag[t] + _K1) for t, w in idf.items() if bag[t])

        order = sorted(range(n), key=lambda i: (-score(i), i))
        # Re-stamp score with the rerank score so downstream can threshold on it.
        return [chunks[i].model_copy(update={"score": round(score(i), 4)}) for i in order[:top_k]]
