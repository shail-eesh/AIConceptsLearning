# ARD — Architecture Reference Document: PortfolioPilot

| | |
|---|---|
| Status | Draft v1.0 |
| Owner | Shailesh Shahane |
| Date | 2026-07-06 |
| Related | `docs/PRD.md`, `docs/adr/` (decision records), master spec |

## 1. System context

```
[Demo visitor] ──voice/chat──► [PortfolioPilot Web]
[Free quote API]───┐
[News RSS/APIs]────┼──► [Ingestion & MCP layer] ──► [Core system]
[Public filings (NSE/BSE/company sites)]──┘
[Claude Desktop users] ──MCP──► [Published MCP servers]
```

## 2. Component view

| Component | Runtime | Responsibility |
|---|---|---|
| API Gateway | FastAPI (Python 3.12) | AuthN/Z (OIDC), rate limiting, WebSocket/SSE streaming |
| Orchestrator/Router | Python, small LLM | Intent → cheapest capable path (Tier 1/2/3, MCP, agent, plan) |
| Portfolio service | Python module (Tier 1) | Holdings, watchlist, quotes, deterministic P&L |
| Knowledge base | Postgres (Tier 2) | Curated facts: AGM calendar, corporate actions, company master (+light graph edges) |
| RAG service | Python + pgvector (Tier 3) | Contextual chunks, hybrid search (BM25+vector, parallel), rerank, cited synthesis |
| Ingestion pipeline | Kafka consumers | Parse → fact-extract → contextualize (ADR-007, prompt-cached) → chunk → embed |
| News-watcher agent | Python, Kafka, small LLM | Scheduled headline pull → materiality classification → alerts topic |
| Corporate-actions agent | .NET 8 + Semantic Kernel | Calendar building, advance alerts; polyglot showcase |
| MCP servers (x2) | Python, open source | News + market data; consumed internally, installable externally |
| Agent runtime | Python | ADR-008: state machine, budgets, failure taxonomy, replay |
| Guardrails/evals | promptfoo/custom + CI | Advice refusal, injection defense, golden set, trajectory evals |
| Observability | OTel + Langfuse + Grafana | Traces (cross-language), LLM telemetry, public dashboards |

## 3. Data stores
- **Postgres** — relational (portfolio, KB facts, agent run state) **+ pgvector HNSW** (contextual chunk embeddings). Revisit-threshold documented: ~5M vectors / 100 QPS.
- **Redis** — exact + semantic cache (epoch-keyed, TTL by data class), rate limits, sessions.
- **Object store (S3-compatible)** — raw filing PDFs (replay source of truth together with Kafka document topic).
- **Kafka topics** — `documents.raw`, `documents.parsed`, `facts.extracted`, `chunks.embedded`, `news.raw`, `alerts`, `agent.runs.events` (schema-registry governed, backward compatible).

## 4. Key flows
1. **"What's my P&L?"** → router (small model) → Tier-1 tools → synthesis → stream. No RAG touched.
2. **"When is X's AGM?"** → Tier-2 KB keyed lookup → answer in ms. No RAG touched.
3. **"What was decided at X's AGM?"** → Tier-3: parallel contextual BM25 + vector → rerank top-20→5 → cited synthesis.
4. **Ingestion** → PDF → parse → (a) facts → KB upsert; (b) contextualize+embed → pgvector. Async, replayable, ~₹1–2/document.
5. **Autonomous alert** → scheduler → news pull → dedupe → materiality classifier → `alerts` → UI badge. Bounded by ADR-008 budgets.
6. **Multi-step research query** → true agent loop (state machine): plan → act (tools/MCP/RAG) → observe → … → synthesize or return partial with explanation.

## 5. Quality attributes → tactics
| Attribute | Tactics | ADR |
|---|---|---|
| Latency | 3-tier routing; semantic cache; parallel retrieval; rerank top-20 only; HNSW; streaming; prompt caching; model tiering; pre-computation by agents | 002, 003 |
| Accuracy/groundedness | Deterministic tools for numbers; KB for facts; contextual retrieval; citations enforced; refusal on out-of-corpus | 002, 007 |
| Security | OIDC; least-privilege tool scopes; injection defenses (data-vs-instruction separation); output sanitization; secrets manager; cost circuit breaker; OWASP LLM Top-10 mapping | 004 |
| Reliability | Circuit breakers per dependency; retry taxonomy; idempotency keys; replayable Kafka pipelines; agent checkpointing; chaos drills | 008 |
| Observability | OTel 3-signals cross-language; Langfuse generations; public Grafana; loop-termination reasons logged | 005 |
| Maintainability | Hexagonal architecture; LiteLLM provider abstraction; versioned prompts; eval-gated CI; schema registry; ADRs | 006 |
| Cost | Model tiering; prompt caching; caps + degradation mode; per-feature budgets on dashboard | 003, 006 |

## 6. Constraints
- Solo builder, ~4 hrs/day; each phase must end deployed (master spec §5).
- API spend ≤ ₹2k/month; free-tier infrastructure where possible.
- Synthetic portfolio + delayed free data only; no advice (regulatory posture).
- AWS primary (builder familiarity); Azure mapping documented in README for interview breadth.

## 7. Architecture decisions
Authoritative records in `docs/adr/`:
- ADR-001 Modular monolith first, selective services
- ADR-002 Three-tier retrieval (tools / knowledge base / RAG)
- ADR-003 RAG latency architecture (P50 < 2.5s, P95 < 6s)
- ADR-004 Security architecture (OWASP LLM Top-10)
- ADR-005 Observability (OTel + Langfuse, cross-language)
- ADR-006 Maintainability & evolution (eval-gated CI, versioned prompts)
- ADR-007 Contextual Retrieval (Anthropic) in ingestion
- ADR-008 Agent engineering standards (state machine, budgets, failure taxonomy)

Full rationale, pros/cons, and rejected alternatives: see `PortfolioPilot_Project_Spec.md` §3 and the individual ADR files.
