"""Ingestion CLI: load a JSON corpus into the KB + vector store.

Usage:  uv run python -m portfoliopilot.agents.ingestion.run data/corpus/synthetic.json

Uses Gemini embeddings + LLM by default (set GOOGLE_API_KEY), or the deterministic fakes
when USE_FAKE_EMBEDDINGS=true (retrieval works offline; contextualization/facts/answers need
a real LLM key and degrade gracefully without one).
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from portfoliopilot.adapters.db.engine import create_engine, create_session_factory
from portfoliopilot.adapters.embeddings.fake import FakeEmbedder
from portfoliopilot.adapters.embeddings.gemini import GeminiEmbedder
from portfoliopilot.adapters.llm.litellm_provider import LiteLLMProvider
from portfoliopilot.agents.ingestion.pipeline import IngestionPipeline
from portfoliopilot.config import get_settings
from portfoliopilot.domain.rag import Document, Embedder


def build_embedder() -> Embedder:
    return FakeEmbedder() if get_settings().use_fake_embeddings else GeminiEmbedder()


async def ingest_file(path: Path) -> None:
    settings = get_settings()
    docs = [Document.model_validate(d) for d in json.loads(path.read_text("utf-8"))]

    engine = create_engine()
    factory = create_session_factory(engine)
    pipeline = IngestionPipeline(
        LiteLLMProvider(), build_embedder(), factory, model=settings.llm_small_model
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
    finally:
        await engine.dispose()


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: python -m portfoliopilot.agents.ingestion.run <corpus.json>")
        raise SystemExit(2)
    asyncio.run(ingest_file(Path(sys.argv[1])))


if __name__ == "__main__":
    main()
