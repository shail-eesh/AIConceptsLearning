# ADR-006: Maintainability & evolution

**Status:** Accepted · 2026-07-06

## Decision
- **Hexagonal architecture:** domain core independent of LLM providers, vector store, transport (ports/adapters; LiteLLM behind own interface). Swapping Claude→Bedrock or pgvector→OpenSearch touches one adapter.
- **Prompts as versioned artifacts:** `/prompts`, semver'd, referenced by version in traces; changes via PR + eval run. No production prompt editing.
- **Eval-gated CI:** unit → integration → LLM eval suite (golden set) → deploy. Accuracy regression blocks the pipeline.
- **Schema evolution:** Kafka schema registry, backward-compatible rules; REST under `/v1`.
- **AI testing pyramid:** deterministic unit tests → contract tests → retrieval quality (recall@k) → end-to-end LLM evals → prod canary questions hourly.
- **Cost as first-class NFR:** per-feature budgets; monthly cap with automatic degradation mode (smaller models + cache-only news).
- **Runbooks + ADRs in-repo.**

## Consequences
(+) Provider portability, safe iteration, senior-architect evidence. (−) Process overhead for a solo project — the discipline is part of the demo.
