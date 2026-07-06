"""Deterministic fake embedder for offline tests.

CONCEPT: embeddings (testing). Real embeddings need a network call and a key, and aren't
byte-reproducible. This fake maps text → a fixed vector deterministically, so vector-store
and retrieval tests are repeatable with no key.

It's built to have a useful property for tests: identical text → identical vector, and it
uses a **bag-of-words hashing** scheme so texts sharing words get *similar* vectors (nonzero
cosine). That lets retrieval tests assert "the query finds the chunk that shares its words"
without a real semantic model.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence

# Match the real embedder's dimension so both fit the same pgvector(768) column — tests
# using the fake exercise the exact same schema as production.
_DIM = 768
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _token_bucket(token: str) -> int:
    digest = hashlib.sha1(token.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % _DIM


class FakeEmbedder:
    """Hashing bag-of-words embedder. Implements `Embedder`."""

    @property
    def dimension(self) -> int:
        return _DIM

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * _DIM
        for token in _TOKEN_RE.findall(text.lower()):
            vec[_token_bucket(token)] += 1.0
        # L2-normalize so cosine similarity is just the dot product; keeps scales comparable.
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0:
            return vec
        return [v / norm for v in vec]
