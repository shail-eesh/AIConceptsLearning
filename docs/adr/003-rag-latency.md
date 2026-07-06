# ADR-003: RAG latency architecture

**Status:** Accepted · 2026-07-06 · **Targets:** P50 < 2.5s, P95 < 6s voice-to-first-token; Tier-1 P99 < 1.5s

## Decision (tactics and trade-offs)
1. **Semantic cache (Redis)** — cosine-match recent Q&A; ~100ms hits. Staleness controls: data-version epoch keys, per-user scoping for portfolio answers, 15-min TTL for news.
2. **Parallel retrieval** — BM25 ∥ vector (asyncio.gather), merge, rerank: max(t1,t2) not t1+t2.
3. **Rerank top-20 → top-5** with small cross-encoder (API first, local upgrade path).
4. **pgvector HNSW** (not IVFFlat) — recall/latency at this scale; params documented.
5. **Streaming everywhere** — perceived latency is the real metric.
6. **Prompt caching** — static system prompt + tool schemas; cuts input cost and TTFT.
7. **Model tiering** — small model routes/classifies; large model only synthesizes.
8. **Pre-computation** — Kafka agents pre-embed/hot-cache watchlist entities.
9. **Latency budget table** tracked as OTel spans vs SLO dashboards — measured, not claimed; dashboard public.

## Consequences
(+) Demo-grade snappiness with documented engineering. (−) Cache invalidation complexity; more moving parts — each instrumented.
