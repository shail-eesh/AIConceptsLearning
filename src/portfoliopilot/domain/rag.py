"""Domain models + ports for retrieval (Tier-2 knowledge base + Tier-3 RAG).

CONCEPT: three-tier retrieval (ADR-002). This module holds the *shapes* for the retrieval
tiers, all pure:
  * `Document` / `Chunk` — the RAG (Tier-3) corpus: unstructured filing text, chunked and
    (per ADR-007) given a situating context before embedding.
  * `Fact` — the knowledge base (Tier-2): exact, structured facts extracted from filings.
  * `RetrievedChunk` — a search hit with score + citation.
Ports: `Embedder` (text → vectors) and `Reranker` (reorder hits by relevance). Concrete
adapters (Gemini, pgvector, a cross-encoder) live in `adapters/`.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class DocType(StrEnum):
    """The kinds of public filings we ingest."""

    AGM_NOTICE = "agm_notice"
    VOTING_RESULTS = "voting_results"
    ANNUAL_REPORT = "annual_report"
    CONCALL_TRANSCRIPT = "concall_transcript"
    OTHER = "other"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Document(_Frozen):
    """A source filing. `id` is assigned by persistence."""

    id: int | None = None
    ticker: str
    title: str
    doc_type: DocType
    source: str  # filename or URL (public download)
    full_text: str


class Chunk(_Frozen):
    """One chunk of a document, with its ADR-007 situating context.

    `embed_text` (context + text) is what gets embedded AND indexed for BM25 — the whole
    point of contextual retrieval. `page`/`section` support exact citations.
    """

    text: str
    context: str = ""  # LLM-generated situating context (ADR-007); "" if not contextualized
    ordinal: int = 0
    page: int | None = None
    section: str | None = None

    @property
    def embed_text(self) -> str:
        """Text used for embedding + BM25: situating context prepended to the chunk."""
        return f"{self.context}\n\n{self.text}".strip() if self.context else self.text


class Fact(_Frozen):
    """A structured Tier-2 fact extracted from a filing (keyed lookup, zero hallucination).

    `attributes` is a small typed bag (e.g. {"agm_date": "2025-08-14"} or
    {"dividend_per_share": "8.00"}); `kind` categorizes it for keyed lookup by (ticker, kind).
    """

    ticker: str
    kind: str  # e.g. "agm_date", "dividend", "ex_date", "company_master"
    attributes: dict[str, Any]
    effective_date: date | None = None
    source: str = ""  # provenance: the document this fact came from


class RetrievedChunk(_Frozen):
    """A search hit: the chunk text + a relevance score + a citation string."""

    text: str
    score: float
    ticker: str
    document_title: str
    page: int | None = None
    section: str | None = None

    @property
    def citation(self) -> str:
        loc = f", p.{self.page}" if self.page is not None else ""
        sec = f" §{self.section}" if self.section else ""
        return f"{self.document_title}{sec}{loc}"


@runtime_checkable
class Embedder(Protocol):
    """Turns text into vectors. Batch API to amortize per-call overhead."""

    @property
    def dimension(self) -> int:
        """Vector dimension (must match the pgvector column)."""
        ...

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one embedding per input text, in order."""
        ...


@runtime_checkable
class Reranker(Protocol):
    """Reorders candidate chunks by relevance to a query (precision booster, ADR-003)."""

    async def rerank(
        self, query: str, chunks: Sequence[RetrievedChunk], *, top_k: int
    ) -> list[RetrievedChunk]:
        """Return the top_k most relevant chunks, best first."""
        ...


class RagAnswer(_Frozen):
    """A grounded answer with its citations (or a refusal if out-of-corpus)."""

    answer: str
    citations: list[str] = Field(default_factory=list)
    refused: bool = False
