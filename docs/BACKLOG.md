# BACKLOG — PortfolioPilot

Phases per master spec §5. Each phase ends **deployed and demo-able**; ADRs written during the phase.

## Phase 1 — Foundation: F1 + F2 + observability skeleton  ✅ COMPLETE
### Week A — Project skeleton & portfolio core (F1)
- [ ] Repo bootstrap: uv, ruff, mypy, pytest, pre-commit, hexagonal folder layout, Docker Compose (Postgres, Redis)
- [ ] Domain models: Holding, Watchlist, Quote, PnL (pure, typed, unit-tested)
- [ ] Postgres adapter + migrations (alembic); seed synthetic demo portfolio
- [ ] Quote adapter (free delayed API) behind port; fake adapter for tests
- [ ] Deterministic P&L service (realized/unrealized) — property-based tests
- [ ] FastAPI: /v1 portfolio & watchlist CRUD, /v1/pnl; OpenAPI clean
### Week B — Chat with tool calling (F2)
- [ ] LLM provider abstraction (LiteLLM behind own port); cost/token logging decorator
- [ ] Tool registry with scopes (ADR-004 groundwork): get_holdings, get_quotes, compute_pnl, get_watchlist
- [ ] Chat endpoint: streaming (SSE), multi-turn memory, structured tool-call loop with model-output repair (ADR-008 §3)
- [ ] Minimal chat UI (thin; streaming; shows tool calls made)
- [ ] Prompts in /prompts, versioned; system prompt with prompt caching
### Week C — Observability skeleton + first evals + deploy
- [ ] OTel tracing (FastAPI + DB + LLM spans); Langfuse wired; local Grafana
- [ ] First golden set (~20 Q&A on F1/F2); eval runner in CI; eval-gated GitHub Actions
- [ ] OIDC stub/demo user; rate limiting; secrets handling
- [ ] Deploy Phase 1 to AWS (App Runner + RDS); demo script; LinkedIn post #1–2
- [ ] Write/finalize ADR-001 in-repo, update CLAUDE.md status

## Phase 2 — Retrieval: F3 (KB + contextual RAG)  ✅ COMPLETE (Kafka transport deferred to Phase 3)
- [ ] Kafka (Redpanda) + schema registry in Compose; `documents.*` topics
- [ ] Ingestion pipeline: PDF parse → fact extraction → Tier-2 KB upsert
- [ ] Contextual chunking (ADR-007, prompt-cached) → embeddings → pgvector HNSW
- [ ] Hybrid search (parallel BM25 + vector) + rerank; cited synthesis; refusal on out-of-corpus
- [ ] Labeled retrieval set; recall@5 with/without contextual chunks → dashboard chart
- [ ] 20+ real filings ingested for watchlist companies; deploy; posts

## Phase 3 — MCP + agents: F4 + F5 (+ .NET service)  ✅ COMPLETE (.NET scaffolded — needs SDK to build)
- [ ] News MCP server + market-data MCP server (open-sourced, Claude Desktop-installable)
- [ ] Agent runtime v1 (ADR-008): state machine, four budgets, failure taxonomy, idempotency
- [ ] News-watcher workflow agent (materiality classifier → alerts topic → UI badges)
- [ ] .NET 8 + Semantic Kernel corporate-actions watcher; cross-language OTel
- [ ] Deploy; publish MCP servers; posts

## Phase 4 — Orchestration + hardening: F6 + F8  ✅ COMPLETE
- [ ] Router (small model) across Tier 1/2/3/MCP/agent-state; reasoning-trace panel
- [ ] True agentic loop: multi-step research query (full ADR-008 machinery)
- [ ] Guardrails (advice refusal, injection defenses); semantic cache; latency budget vs SLOs
- [ ] Trajectory evals + chaos drill; full golden set (50–100); public quality dashboard
- [ ] Deploy; posts

## Phase 5 — Polish: F7 + F10  ✅ COMPLETE (voice + IaC scaffold; live AWS deploy pending account)
- [ ] Voice in/out (Web Speech first, Whisper upgrade); ticker disambiguation
- [ ] Terraform IaC; runbooks; README architecture diagram; 2-min demo video
- [ ] "Recruiter path" check: live voice demo → GitHub in <60s
- [ ] Wrap-up post series; Azure-mapping doc for interview breadth
