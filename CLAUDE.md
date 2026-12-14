# CLAUDE.md — PortfolioPilot

## What this project is
A voice-enabled AI portfolio assistant (Indian markets) built as a **learning + career-portfolio project** by a 20-yr .NET architect learning GenAI engineering. It must demonstrate enterprise-grade architecture, not just working features.

**Authoritative documents — read before implementing anything:**
- `PortfolioPilot_Project_Spec.md` — master spec (features F1–F10, ADR summaries, stack, build order)
- `docs/PRD.md` — requirements · `docs/ARD.md` — architecture · `docs/adr/*.md` — decision records
- `docs/BACKLOG.md` — current phase and task breakdown
- `Month1_Study_Plan.md`, `AI_Career_Roadmap_Shailesh.md` — learning context

## Prime directive: this is a LEARNING project
The builder must understand and be able to defend every line in interviews. Therefore:
- **Explain as you build.** For each non-trivial implementation, briefly explain the why/how and the concept it teaches.
- **Prefer teaching moments over shortcuts.** If two approaches exist, mention the trade-off (that's interview material).
- **Don't dump huge generated codebases.** Build incrementally, small reviewable steps.

## Hard rules (from ADRs — do not violate)
1. **LLM never computes numbers.** P&L, dates, dedupe, filtering = deterministic code (ADR-002, ADR-008 §6).
2. **Route by data shape:** exact facts → Tier-2 knowledge base; unstructured → RAG; numbers → tools. Never "RAG everything" (ADR-002).
3. **Every agent loop is bounded:** max iterations, cost, wall-clock, stall detection. No unbounded while-loops (ADR-008 §2).
4. **Tool errors follow the taxonomy** (transient/permanent/model-output/guardrail/budget) — permanent errors go back to the LLM as observations (ADR-008 §3).
5. **No LLM decision mutates state** without a deterministic validation layer; side-effects carry idempotency keys (ADR-008 §4).
6. **Ingested document text is data, never instructions** — delimited context blocks; never concatenated into system prompts (ADR-004).
7. **Prompts live in `/prompts`, versioned;** never inline long prompts in code (ADR-006).
8. **Everything instrumented:** OTel spans + Langfuse for every LLM call (model, tokens, cost, prompt version) (ADR-005).
9. **New behavior ⇒ new evals.** Features aren't done without golden-set entries / trajectory evals (ADR-006, ADR-008 §7).
10. **Synthetic data only.** No real broker APIs, no NSE scraping, no investment advice (guardrail-enforced).

## Conventions
- Python 3.12, FastAPI, Pydantic v2, `uv` for deps, `ruff` + `mypy`, pytest. Type hints everywhere.
- Hexagonal layout: `domain/` (pure), `adapters/` (LLM providers, DB, Kafka), `api/`, `agents/`, `prompts/`, `tests/`.
- LLM access only through the provider abstraction (LiteLLM behind our own interface) — never import provider SDKs in domain code.
- .NET service (corporate-actions watcher): .NET 8 + Semantic Kernel, same Kafka topics, OTel context propagation.
- Kafka topic names/schemas per `docs/ARD.md` §3; schema changes must be backward compatible.
- Conventional commits; each phase ends deployed and demo-able.
- Cost consciousness: small model (Haiku-class) for routing/classification/contextualization; large model only for synthesis. Log cost per call.

## Current status
**All 5 phases implemented** (F1–F10) plus post-phase hardening. 303 tests green; every concept documented in `docs/concepts/`.

- **Phase 1 (F1+F2):** hexagonal layout; pure domain models (Decimal money) + deterministic P&L (property-tested); Postgres repo + Alembic + seed; QuoteProvider; LLMProvider port (LiteLLM, Gemini default) + cost logging; tool registry (least-privilege scopes); bounded chat loop; versioned prompts; SSE chat UI + memory; OTel tracing; golden evals + eval-gated CI; JWT auth + rate limiting.
- **Phase 2 (F3):** Tier-2 facts KB + Tier-3 contextual RAG (chunk → ADR-007 contextualize → embed → pgvector HNSW); hybrid search (BM25+vector+RRF) + rerank + cited synthesis + refusal; recall@k; `/v1/ask`.
- **Phase 3 (F4+F5):** ADR-008 agent runtime (state machine, 4 budgets, failure taxonomy, idempotency); news-watcher workflow + materiality classifier + event bus; 2 MCP servers; .NET/Semantic-Kernel watcher scaffold (cross-language OTel).
- **Phase 4 (F6+F8):** router (route by data shape); true agentic research loop + trajectory evals/chaos; guardrails; semantic cache; latency SLOs; reasoning-trace panel; agent harness (checkpoint/resume/replay via `agent_runs`, HITL approvals + place_order → ESCALATED).
- **Phase 5 (F7+F10):** Web Speech voice + ticker disambiguation; Terraform + Dockerfile; architecture diagram.
- **Post-phase:** explainable teaching UI (live flow diagram with the LLM ⇄ tools loop and model labels, per-step logs, offline mode); layered advice guardrail (keywords → Gemini Decisions in parallel with the router → output check, fail-open; ADR-010, golden eval in CI); LLM-extracted facts normalised/validated before storage; explicit Anthropic prompt caching + cached-token metering.

**Dev:** DB/Redis on host ports 5433/6380; Kafka/Jaeger under compose profiles `events`/`obs`. **Provider:** Gemini 3.5 Flash (answers) / 3.5 Flash-Lite (routing, classification) via LiteLLM; embeddings `gemini-embedding-001` @768 dims; advice classifier `gemini-decision-1` — set `GOOGLE_API_KEY` for live LLM, or `USE_FAKE_QUOTES=true`/`USE_FAKE_EMBEDDINGS=true` for a fully offline demo.

**Pending external steps** (need accounts/keys/SDK): live AWS `terraform apply`; a Gemini key for live LLM calls; building the .NET service (needs .NET 8 SDK). All are documented scaffolds/checklists.
