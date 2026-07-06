# ADR-002: Three-tier retrieval — right tool per data shape

**Status:** Accepted · 2026-07-06

## Context
"RAG everything" is slow, costly, and probabilistic for questions that are exact lookups or arithmetic.

## Decision
Route by data shape:
- **Tier 1 — deterministic tools/SQL:** portfolio, prices, P&L. LLM never computes numbers.
- **Tier 2 — curated knowledge base ("LLM wiki"):** stable structured facts (AGM/EGM calendar, corporate actions, company master, light graph edges). Fed by LLM fact-extraction at ingestion, validated, upserted. Keyed lookup: ms-fast, zero hallucination surface.
- **Tier 3 — RAG:** genuinely unstructured content (meeting outcomes, commentary, risk factors). Contextual chunks + hybrid search + rerank (ADR-003/007).

## Consequences
- (+) Best latency/accuracy per query class; graceful degradation (Tier 2 up even if vector search down).
- (−) Fact-extraction pipeline to build; two stores kept consistent — mitigated by single ingestion event source on Kafka (replayable).

## Alternatives rejected
Fine-tuning for knowledge injection (facts change daily; bakes in stale data); GraphRAG everywhere (overkill; light edges in Tier 2 capture the value).
