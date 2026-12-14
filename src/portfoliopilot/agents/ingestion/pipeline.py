"""Ingestion pipeline orchestrator.

CONCEPT: two-outputs-per-document ingestion (ADR-002) + replayability
(see docs/concepts/contextual-retrieval.md, docs/concepts/fact-extraction-kb.md)

One document → two stores:
  (a) validated facts  → Tier-2 knowledge base (`FactRepository`)
  (b) contextual chunks → embeddings → Tier-3 vector store (`ChunkWriter`)

Both are derived from the SAME document, so re-running ingestion is safe and reproducible:
facts upsert on a stable key, and (in production) the document topic on Kafka is the replay
source of truth. Here the pipeline runs synchronously (callable) so it's testable offline
with a fake LLM + fake embedder; in Phase 3 the async agent runtime drives it over Kafka.

The document text is always passed to the LLM as a delimited data block (ADR-004); a
prompt-injection scan flags suspicious documents for review without blocking ingestion.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from portfoliopilot.adapters.vectorstore.chunks import ChunkWriter
from portfoliopilot.adapters.vectorstore.facts import FactRepository
from portfoliopilot.agents.ingestion.chunk import chunk_document
from portfoliopilot.agents.ingestion.contextualize import contextualize_chunks
from portfoliopilot.agents.ingestion.facts import extract_facts
from portfoliopilot.agents.ingestion.parse import scan_for_injection
from portfoliopilot.domain.llm import LLMProvider
from portfoliopilot.domain.rag import Document, Embedder, Fact

logger = logging.getLogger("portfoliopilot.ingestion")


@dataclass
class IngestionResult:
    document_id: int
    n_facts: int
    n_chunks: int
    injection_flags: list[str]


class IngestionPipeline:
    """Runs parse → facts + contextual chunks → embed → store for one document."""

    def __init__(
        self,
        llm: LLMProvider,
        embedder: Embedder,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        model: str,
        contextualize: bool = True,
        llm_enabled: bool = True,
    ) -> None:
        self._llm = llm
        self._embedder = embedder
        self._factory = session_factory
        self._model = model
        self._contextualize = contextualize  # toggle for the ADR-007 before/after measurement
        # Offline mode (no API key): skip the two LLM steps instead of failing them. Chunks
        # are still stored and embedded, so retrieval works; facts come from the curated file.
        self._llm_enabled = llm_enabled

    async def ingest(self, document: Document) -> IngestionResult:
        # 0. Security screen — flag (don't block); the text stays data downstream (ADR-004).
        flags = scan_for_injection(document.full_text)
        if flags:
            logger.warning("injection markers in %s: %s", document.source, flags)

        # 1. Tier-2: extract + validate facts. An LLM failure degrades to zero facts rather
        # than crashing the document (resilient ingestion, ADR-008 spirit).
        facts: list[Fact] = []
        try:
            if self._llm_enabled:
                facts = await extract_facts(self._llm, self._model, document)
        except Exception:
            logger.warning(
                "fact extraction failed for %s; continuing", document.source, exc_info=True
            )
            facts = []

        # 2. Tier-3: deterministic chunking.
        chunks = chunk_document(document.full_text)

        # 3. ADR-007: situating context per chunk (skippable for the before/after eval).
        if self._contextualize and self._llm_enabled and chunks:
            try:
                chunks = await contextualize_chunks(
                    self._llm,
                    self._model,
                    document.full_text,
                    chunks,
                    document_title=document.title,
                )
            except Exception:
                logger.warning(
                    "contextualization failed for %s; storing raw chunks",
                    document.source,
                    exc_info=True,
                )

        # 4. Embed the (contextualized) chunk text.
        embeddings = await self._embedder.embed([c.embed_text for c in chunks]) if chunks else []

        # 5. Persist both outputs in one transaction (single source of truth = the document).
        async with self._factory() as session:
            writer = ChunkWriter(session)
            document_id = await writer.add_document(document)
            if chunks:
                await writer.add_chunks(document_id, document.ticker, chunks, embeddings)
            fact_repo = FactRepository(session)
            await fact_repo.delete_by_source(document.source)
            for fact in facts:
                await fact_repo.upsert(fact)
            await session.commit()

        return IngestionResult(
            document_id=document_id,
            n_facts=len(facts),
            n_chunks=len(chunks),
            injection_flags=flags,
        )
