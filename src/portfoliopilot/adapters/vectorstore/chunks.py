"""Chunk writer + hybrid searcher (pgvector + Postgres FTS).

CONCEPT: hybrid retrieval (see docs/concepts/hybrid-retrieval-rerank.md)

Write path (`ChunkWriter`): store a document and its contextualized chunks with embeddings.
Read path (`HybridSearcher`): run **BM25 (Postgres full-text) and vector (pgvector cosine)
search in parallel** (`asyncio.gather` over two connections), then merge with **Reciprocal
Rank Fusion** — so the final ranking gets the best of lexical *and* semantic matching at
`max(t1, t2)` latency, not `t1 + t2` (ADR-003). Both indexes are built over `embed_text`
(context + chunk), i.e. contextual embeddings + contextual BM25 (ADR-007).
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from portfoliopilot.domain.rag import Chunk, Document, RetrievedChunk

_RRF_K = 60  # reciprocal-rank-fusion constant; 60 is the common default


def _vector_literal(vec: Sequence[float]) -> str:
    """pgvector text form: '[0.1,0.2,...]' (cast to ::vector in SQL)."""
    return "[" + ",".join(repr(float(x)) for x in vec) + "]"


class ChunkWriter:
    """Ingestion writes. One instance per ingestion session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_document(self, doc: Document) -> int:
        """Insert a document, replacing any earlier copy from the same `source`.

        Replace-on-reingest keeps ingestion idempotent: running it twice must not store every
        chunk twice (duplicates would crowd the top-k and skew retrieval). Chunks go with
        their document via ON DELETE CASCADE.
        """
        await self._session.execute(
            text("DELETE FROM documents WHERE source = :source"), {"source": doc.source}
        )
        row = (
            await self._session.execute(
                text(
                    "INSERT INTO documents (ticker, title, doc_type, source, full_text) "
                    "VALUES (:ticker, :title, :doc_type, :source, :full_text) RETURNING id"
                ),
                {
                    "ticker": doc.ticker,
                    "title": doc.title,
                    "doc_type": doc.doc_type.value,
                    "source": doc.source,
                    "full_text": doc.full_text,
                },
            )
        ).scalar_one()
        return int(row)

    async def add_chunks(
        self,
        document_id: int,
        ticker: str,
        chunks: Sequence[Chunk],
        embeddings: Sequence[Sequence[float]],
    ) -> None:
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            await self._session.execute(
                text(
                    "INSERT INTO chunks (document_id, ticker, ordinal, text, context, "
                    "embed_text, page, section, embedding) "
                    "VALUES (:doc_id, :ticker, :ordinal, :text, :context, :embed_text, "
                    ":page, :section, (:embedding)::vector)"
                ),
                {
                    "doc_id": document_id,
                    "ticker": ticker,
                    "ordinal": chunk.ordinal,
                    "text": chunk.text,
                    "context": chunk.context,
                    "embed_text": chunk.embed_text,
                    "page": chunk.page,
                    "section": chunk.section,
                    "embedding": _vector_literal(embedding),
                },
            )


class HybridSearcher:
    """Query-time hybrid search. Uses fresh sessions (read-only, safe to parallelize)."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = session_factory

    async def search(
        self,
        query_text: str,
        query_embedding: Sequence[float],
        *,
        ticker: str | None = None,
        k_each: int = 20,
        limit: int = 20,
    ) -> list[RetrievedChunk]:
        # Run lexical + semantic retrieval concurrently on separate connections.
        bm25, vector = await asyncio.gather(
            self._bm25(query_text, ticker, k_each),
            self._vector(query_embedding, ticker, k_each),
        )
        return self._fuse(bm25, vector, limit)

    async def search_explained(
        self,
        query_text: str,
        query_embedding: Sequence[float],
        *,
        ticker: str | None = None,
        k_each: int = 20,
        limit: int = 20,
    ) -> tuple[list[RetrievedChunk], list[RetrievedChunk], list[RetrievedChunk]]:
        """Same as `search`, but also returns the two input rankings (bm25, vector, fused).

        For the teaching UI: seeing a chunk rank #3 by keywords, #1 by meaning and #1 after
        fusion is the clearest way to understand why hybrid search beats either alone.
        """
        bm25, vector = await asyncio.gather(
            self._bm25(query_text, ticker, k_each),
            self._vector(query_embedding, ticker, k_each),
        )
        return bm25, vector, self._fuse(bm25, vector, limit)

    async def _bm25(self, query_text: str, ticker: str | None, k: int) -> list[RetrievedChunk]:
        where_ticker = "AND c.ticker = :ticker" if ticker else ""
        sql = text(
            "SELECT c.text, c.ticker, c.page, c.section, d.title, "
            "ts_rank(c.tsv, q.query) AS score "
            "FROM chunks c JOIN documents d ON d.id = c.document_id, "
            # OR the terms: plainto_tsquery ANDs every word, so a natural-language question
            # ("what did X say about its margin") matches nothing. ts_rank still rewards
            # chunks containing more of the terms, which is the BM25-style behaviour we want.
            "(SELECT replace(plainto_tsquery('english', :q)::text, '&', '|')::tsquery "
            "AS query) q "
            f"WHERE c.tsv @@ q.query {where_ticker} "
            "ORDER BY score DESC LIMIT :k"
        )
        params = {"q": query_text, "k": k}
        if ticker:
            params["ticker"] = ticker
        async with self._factory() as session:
            rows = (await session.execute(sql, params)).mappings().all()
        return [self._to_hit(r, float(r["score"])) for r in rows]

    async def _vector(
        self, query_embedding: Sequence[float], ticker: str | None, k: int
    ) -> list[RetrievedChunk]:
        where_ticker = "WHERE c.ticker = :ticker" if ticker else ""
        # cosine distance operator <=>; score = 1 - distance (higher = more similar).
        sql = text(
            "SELECT c.text, c.ticker, c.page, c.section, d.title, "
            "1 - (c.embedding <=> (:qvec)::vector) AS score "
            "FROM chunks c JOIN documents d ON d.id = c.document_id "
            f"{where_ticker} "
            "ORDER BY c.embedding <=> (:qvec)::vector LIMIT :k"
        )
        params = {"qvec": _vector_literal(query_embedding), "k": k}
        if ticker:
            params["ticker"] = ticker
        async with self._factory() as session:
            rows = (await session.execute(sql, params)).mappings().all()
        return [self._to_hit(r, float(r["score"])) for r in rows]

    @staticmethod
    def _to_hit(row: RowMapping, score: float) -> RetrievedChunk:
        return RetrievedChunk(
            text=row["text"],
            score=score,
            ticker=row["ticker"],
            document_title=row["title"],
            page=row["page"],
            section=row["section"],
        )

    @staticmethod
    def _fuse(
        bm25: list[RetrievedChunk], vector: list[RetrievedChunk], limit: int
    ) -> list[RetrievedChunk]:
        """Reciprocal Rank Fusion: combine two ranked lists without tuning score scales.

        RRF score = sum over lists of 1/(k + rank). Rank-based, so it doesn't matter that
        BM25 and cosine scores live on different scales — a robust, standard merge.
        """
        scores: dict[str, float] = {}
        best: dict[str, RetrievedChunk] = {}
        for ranked in (bm25, vector):
            for rank, hit in enumerate(ranked):
                key = f"{hit.document_title}|{hit.text[:64]}"
                scores[key] = scores.get(key, 0.0) + 1.0 / (_RRF_K + rank)
                best.setdefault(key, hit)
        fused = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        # Attach the fused score so downstream (rerank/synthesis) can see it.
        return [best[key].model_copy(update={"score": score}) for key, score in fused]
