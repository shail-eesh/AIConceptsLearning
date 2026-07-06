# ADR-007: Contextual Retrieval (Anthropic)

**Status:** Accepted · 2026-07-06 · Ref: https://www.anthropic.com/news/contextual-retrieval

## Context
Naive chunking destroys context: "the resolution was passed with 99.2% of votes" retrieves poorly — which company? which meeting? Filings are the worst-case document type for this.

## Decision
At ingestion, each chunk + the whole document go to a small LLM (Haiku-class) that generates a 50–100 token situating context, prepended to the chunk for **both** embedding and BM25 index (Contextual Embeddings + Contextual BM25). Combined with reranking (ADR-003).

Anthropic benchmarks: −35% retrieval failures (contextual embeddings), −49% (+ contextual BM25), −67% (+ rerank). **We reproduce the measurement on our own labeled set** (recall@5 with/without) and publish the before/after chart on the public dashboard.

## Cost control
Prompt caching (document cached once per ingestion run, ~90% input-cost cut) + small model. One-time ~₹1–2 per filing, on the async Kafka path — zero query-latency impact.

## Consequences
(+) Large precision gain on exactly our document type; second demo of prompt caching. (−) Slower/token-costing ingestion; chunking-strategy changes require re-contextualization — mitigated by replayable ingestion from the Kafka document topic.
