"""Ingestion CLI: load a JSON corpus into the KB + vector store.

Usage:  uv run python -m portfoliopilot.agents.ingestion.run data/corpus/synthetic.json

Uses Gemini embeddings + LLM by default (set GOOGLE_API_KEY), or the deterministic fakes
when USE_FAKE_EMBEDDINGS=true. Re-running is safe: each document replaces its earlier copy.

Offline mode (no LLM key): the two LLM steps (fact extraction, chunk contextualization) are
skipped, and the Tier-2 knowledge base is filled from `data/corpus/curated_facts.json`
instead. Same table, same validation shape — a human-curated KB is a legitimate Tier-2
source in its own right; LLM extraction is how it scales to thousands of filings.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from portfoliopilot.adapters.db.engine import create_engine, create_session_factory
from portfoliopilot.adapters.embeddings.fake import FakeEmbedder
from portfoliopilot.adapters.embeddings.gemini import GeminiEmbedder
from portfoliopilot.adapters.llm.litellm_provider import LiteLLMProvider
from portfoliopilot.adapters.vectorstore.facts import FactRepository
from portfoliopilot.agents.ingestion.pipeline import IngestionPipeline
from portfoliopilot.config import get_settings
from portfoliopilot.domain.rag import Document, Embedder, Fact

CURATED_FACTS = Path(__file__).resolve().parents[4] / "data" / "corpus" / "curated_facts.json"


def build_embedder() -> Embedder:
    return FakeEmbedder() if get_settings().use_fake_embeddings else GeminiEmbedder()


async def ingest_file(path: Path) -> None:
    settings = get_settings()
    docs = [Document.model_validate(d) for d in json.loads(path.read_text("utf-8"))]

    engine = create_engine()
    factory = create_session_factory(engine)
    live = settings.llm_live
    print("mode:", "live LLM" if live else "offline (LLM steps skipped, curated facts used)")
    pipeline = IngestionPipeline(
        LiteLLMProvider(),
        build_embedder(),
        factory,
        model=settings.llm_small_model,
        llm_enabled=live,
    )
    try:
        for doc in docs:
            result = await pipeline.ingest(doc)
            print(
                f"ingested {doc.ticker:<10} '{doc.title}': "
                f"{result.n_chunks} chunks, {result.n_facts} facts"
                + (
                    f", {len(result.injection_flags)} injection flags"
                    if result.injection_flags
                    else ""
                )
            )
        if not live:
            await load_curated_facts(factory)
    finally:
        await engine.dispose()


async def load_curated_facts(factory: async_sessionmaker[AsyncSession]) -> None:
    """Upsert the hand-curated Tier-2 facts (offline mode)."""
    facts = [Fact.model_validate(f) for f in json.loads(CURATED_FACTS.read_text("utf-8"))]
    async with factory() as session:
        repo = FactRepository(session)
        for fact in facts:
            await repo.upsert(fact)
        await session.commit()
    print(f"loaded {len(facts)} curated facts into the knowledge base")


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: python -m portfoliopilot.agents.ingestion.run <corpus.json>")
        raise SystemExit(2)
    asyncio.run(ingest_file(Path(sys.argv[1])))


if __name__ == "__main__":
    main()
