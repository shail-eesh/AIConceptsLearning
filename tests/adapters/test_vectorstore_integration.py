"""Integration tests for the pgvector store + facts KB (real Postgres, fake embedder).

Exercises the actual SQL: vector column round-trip, HNSW/FTS hybrid search, JSONB facts.
Self-skips when Postgres is unreachable.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from portfoliopilot.adapters.db.engine import create_engine, create_session_factory
from portfoliopilot.adapters.embeddings.fake import FakeEmbedder
from portfoliopilot.adapters.vectorstore.chunks import ChunkWriter, HybridSearcher
from portfoliopilot.adapters.vectorstore.facts import FactRepository
from portfoliopilot.domain.rag import Chunk, DocType, Document, Fact

pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_engine()
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, ConnectionError) as exc:
        await engine.dispose()
        pytest.skip(f"Postgres not reachable: {exc}")

    fac = create_session_factory(engine)
    # Clean any prior test rows (schema comes from migrations).
    async with fac() as s:
        await s.execute(text("DELETE FROM chunks WHERE ticker = 'ITEST'"))
        await s.execute(text("DELETE FROM documents WHERE ticker = 'ITEST'"))
        await s.execute(text("DELETE FROM facts WHERE ticker = 'ITEST'"))
        await s.commit()
    try:
        yield fac
    finally:
        async with fac() as s:
            await s.execute(text("DELETE FROM chunks WHERE ticker = 'ITEST'"))
            await s.execute(text("DELETE FROM documents WHERE ticker = 'ITEST'"))
            await s.execute(text("DELETE FROM facts WHERE ticker = 'ITEST'"))
            await s.commit()
        await engine.dispose()


async def test_hybrid_search_finds_relevant_chunk(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    embedder = FakeEmbedder()
    chunks = [
        Chunk(
            text="The board approved a final dividend of 8 rupees per share.",
            ordinal=0,
            context="Reliance FY25 AGM voting results, resolution 4.",
        ),
        Chunk(
            text="The company opened a new petrochemical plant in Gujarat.",
            ordinal=1,
            context="Reliance FY25 annual report, operations.",
        ),
        Chunk(
            text="Directors were reappointed for a five year term.",
            ordinal=2,
            context="Reliance FY25 AGM voting results, resolution 2.",
        ),
    ]
    embeddings = await embedder.embed([c.embed_text for c in chunks])

    async with factory() as session:
        writer = ChunkWriter(session)
        doc_id = await writer.add_document(
            Document(
                ticker="ITEST",
                title="Reliance FY25 AGM",
                doc_type=DocType.VOTING_RESULTS,
                source="test.pdf",
                full_text="...",
            )
        )
        await writer.add_chunks(doc_id, "ITEST", chunks, embeddings)
        await session.commit()

    searcher = HybridSearcher(factory)
    query = "what dividend was approved"
    (qvec,) = await embedder.embed([query])
    hits = await searcher.search(query, qvec, ticker="ITEST", k_each=10, limit=3)

    assert hits, "expected at least one hit"
    # The dividend chunk shares the most words with the query -> should rank first.
    assert "dividend" in hits[0].text.lower()
    assert hits[0].citation.startswith("Reliance FY25 AGM")


async def test_facts_upsert_and_lookup(factory: async_sessionmaker[AsyncSession]) -> None:
    async with factory() as session:
        repo = FactRepository(session)
        await repo.upsert(
            Fact(
                ticker="ITEST",
                kind="agm_date",
                attributes={"agm_date": "2025-08-14"},
                effective_date=date(2025, 8, 14),
                source="test.pdf",
            )
        )
        # Re-upsert same key updates, not duplicates.
        await repo.upsert(
            Fact(
                ticker="ITEST",
                kind="agm_date",
                attributes={"agm_date": "2025-08-15"},
                effective_date=date(2025, 8, 15),
                source="test.pdf",
            )
        )
        await session.commit()

        facts = await repo.lookup("itest", "agm_date")
    assert len(facts) == 1  # upsert, not duplicate
    assert facts[0].attributes["agm_date"] == "2025-08-15"
