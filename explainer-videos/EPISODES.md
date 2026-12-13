# Episode plan — PortfolioPilot explainer series

One folder per episode under `episodes/epNN/`. Each episode teaches the concept(s) below
in depth: problem → diagram → real code → why / what we gained / rejected alternatives →
recap + 3-question quiz → teaser for the next episode.

Status: ✅ rendered · 🎙 narrated · 📝 scripted + scenes · ⬜ not started

| # | Title | Concept docs (`docs/concepts/`) | Key code / ADR | Batch | Status |
|---|---|---|---|---|---|
| 01 | The Big Picture | INDEX (overview) | ADR-001/002/008 | pilot | ✅ |
| 02 | Hexagonal Architecture & the Domain Core | hexagonal-architecture | `src/portfoliopilot/__init__.py`, `domain/ports.py`, import-linter config | local | ⬜ |
| 03 | Domain Modelling with Pydantic v2 (money as Decimal) | pydantic-domain-modeling | `domain/models.py` | A | ⬜ |
| 04 | Deterministic P&L & Property-Based Testing | deterministic-pnl | `domain/pnl.py`, `tests/domain/test_pnl.py` | A | ⬜ |
| 05 | Repository Pattern, Ports as Protocols, Fakes vs Mocks | repository-pattern-ports, quote-provider-port | `domain/ports.py`, `adapters/inmemory.py`, `adapters/quotes/` | A | ⬜ |
| 06 | Python Tooling (uv, ruff, mypy, import-linter) & Docker Compose Dev Env | python-tooling-uv-ruff-mypy, docker-compose-dev-env | `pyproject.toml`, `docker-compose.yml` | A | ⬜ |
| 07 | Database Migrations with Alembic | database-migrations-alembic | `migrations/` | B | ⬜ |
| 08 | FastAPI Dependency Injection & API Versioning | fastapi-di-versioning | `api/routers/`, `api/dependencies.py` | B | ⬜ |
| 09 | The LLM Provider Port: LiteLLM, Model Tiering, Cost Logging | llm-provider-abstraction | `domain/llm.py`, `adapters/llm/` | B | ⬜ |
| 10 | Tool Calling & Least-Privilege Tool Scopes | tool-registry-scopes | `agents/tools/registry.py`, `portfolio_tools.py` | B | ⬜ |
| 11 | The Chat Loop: Structured Outputs & a Bounded Repair Loop | chat-tool-loop | `agents/chat/engine.py` | C | ⬜ |
| 12 | Streaming Chat: SSE, EventSource & Redis Memory | sse-chat-ui | `api/routers/chat.py`, `adapters/session_redis.py`, `api/templates/chat.html` | C | ⬜ |
| 13 | Prompts as Code: Versioning & Prompt Caching | prompt-versioning-caching | `prompts/`, `agents/prompts.py` | C | ⬜ |
| 14 | Observability: OpenTelemetry & Langfuse | observability-otel | `adapters/observability/` | C | ⬜ |
| 15 | Evals & Eval-Gated CI | evals-eval-gated-ci | `evals/`, `.github/workflows/ci.yml` | D | ⬜ |
| 16 | Auth, Rate Limiting & Cost-DoS Defence | auth-ratelimit | `api/security.py`, `adapters/auth.py`, `adapters/ratelimit.py` | D | ⬜ |
| 17 | Three-Tier Retrieval & LLM Fact Extraction into a Knowledge Base | fact-extraction-kb | ADR-002, `agents/ingestion/facts.py` | D | ⬜ |
| 18 | Chunking & Anthropic Contextual Retrieval | contextual-retrieval | ADR-007, `agents/ingestion/chunk.py`, `contextualize.py`, `parse.py` | D | ⬜ |
| 19 | Embeddings & pgvector HNSW | embeddings-vectorstore | `adapters/embeddings/`, `adapters/vectorstore/` | E | ⬜ |
| 20 | Hybrid Search (BM25 + Vector + RRF) & Reranking | hybrid-retrieval-rerank | `adapters/vectorstore/chunks.py`, `adapters/rerank.py` | E | ⬜ |
| 21 | Grounded Answers: Citations, Refusal & Measuring recall@k | rag-synthesis-citations, contextual-retrieval (metrics) | `agents/rag/synthesize.py`, `evals/retrieval.py` | E | ⬜ |
| 22 | MCP: Building Your Own MCP Servers | mcp-servers | `mcp_servers/` | E | ⬜ |
| 23 | The Agent Runtime: State Machine, Failure Taxonomy, Idempotency | agent-runtime-adr008 | `agents/runtime/` (machine, budgets, errors, idempotency) | F | ⬜ |
| 24 | Workflow vs Agent: the News Watcher, LLM Classifiers & Kafka Events | news-watcher-workflow | `agents/watchers/`, `adapters/eventbus.py` | F | ⬜ |
| 25 | Polyglot: .NET Semantic Kernel & Cross-Language Tracing | dotnet-semantic-kernel | `dotnet/` | F | ⬜ |
| 26 | BONUS · Code Mode for MCP (built & measured in this repo) | new: code-mode-mcp (+ ADR-009) | new code | G | ⬜ |
| 27 | The Router / Orchestrator: Cheapest Capable Path | router-orchestrator | `agents/orchestrator/router.py` | F | ⬜ |
| 28 | The True Agentic Loop: Research Agent, Context Compaction, Trajectory Evals & Chaos | router-orchestrator, agent-runtime-adr008 | `agents/orchestrator/research.py`, `tests/agents/test_research_agent.py` | H | ⬜ |
| 29 | Agent Harness: Checkpoint/Resume/Replay & Human-in-the-Loop Approvals | agent-harness-loop-engineering | `agents/runtime/store.py`, `approvals.py`, `api/routers/agent_admin.py` | H | ⬜ |
| 30 | Guardrails: Advice Refusal & Prompt-Injection Defence (OWASP LLM Top 10) | guardrails-semantic-cache (guardrails), auth-ratelimit (injection) | `domain/guardrails.py`, ADR-004 | H | ⬜ |
| 31 | Semantic Caching & Latency SLOs | guardrails-semantic-cache (cache) | `adapters/cache/semantic.py`, `adapters/observability/slo.py`, ADR-003 | I | ⬜ |
| 32 | Voice: Web Speech STT/TTS & Ticker Disambiguation | voice-pipeline | `api/templates/chat.html`, `domain/disambiguation.py` | I | ⬜ |
| 33 | Infrastructure as Code: Terraform, Docker & Eval-Gated Deployment | iac-terraform | `infra/`, `Dockerfile`, `.github/workflows/` | I | ⬜ |
| 34 | Capstone: End-to-End Walkthrough & Interview Q&A | all | — | I | ⬜ |

Batches A–I are prepared in parallel (scripts + scenes + metadata); narration and
rendering happen on the laptop as each batch lands. Batch G first implements Code Mode
in the codebase (with ADR-009, tests, evals, a concept doc), then scripts episode 26.
