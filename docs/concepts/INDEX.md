# Concept Index — the learning map

This is the spine of the project's **learning documentation system** (CLAUDE.md prime
directive: *be able to defend every line in an interview*). Every non-trivial technical
concept the codebase demonstrates gets one doc here, using the fixed template in
[`_TEMPLATE.md`](_TEMPLATE.md).

**How to use it**
- Browsing to learn? Read the concept doc, then jump to the *Code entry point*.
- Reading code and hit a `# CONCEPT: <name>` marker? Find that name below.
- Every row links concept → code → governing ADR → the phase it lands in.

**Status legend:** ⬜ planned · 🟡 in progress · ✅ implemented (doc + code exist)

> The full curriculum is seeded up front so the whole learning arc is visible.
> Rows flip to ✅ as each concept is actually built.

## Phase 1 — Foundation (F1 portfolio core + F2 chat with tool calling)

| Concept | Status | Code entry point | ADR |
|---|---|---|---|
| [Hexagonal architecture (ports & adapters)](hexagonal-architecture.md) | ✅ | `src/portfoliopilot/__init__.py` | 001, 006 |
| [Python tooling: uv, ruff, mypy](python-tooling-uv-ruff-mypy.md) | ✅ | `pyproject.toml` | 006 |
| [Docker Compose dev environment](docker-compose-dev-env.md) | ✅ | `docker-compose.yml` | 001 |
| [Pydantic v2 domain modeling](pydantic-domain-modeling.md) | ✅ | `domain/models.py` | 006 |
| [Property-based testing (hypothesis)](deterministic-pnl.md) | ✅ | `tests/domain/test_pnl.py` | 006 |
| [Deterministic-first design (LLM never computes numbers)](deterministic-pnl.md) | ✅ | `domain/pnl.py` | 002, 008 |
| [Repository pattern & ports as Protocols](repository-pattern-ports.md) | ✅ | `domain/ports.py` | 001 |
| [Database migrations (Alembic)](database-migrations-alembic.md) | ✅ | `migrations/` | 006 |
| [Fakes vs mocks in tests](repository-pattern-ports.md) | ✅ | `adapters/inmemory.py` | 006 |
| [Third-party isolation & deterministic quotes](quote-provider-port.md) | ✅ | `adapters/quotes/` | 006 |
| [FastAPI dependency injection & API versioning](fastapi-di-versioning.md) | ✅ | `api/routers/` | 001 |
| [LLM provider abstraction (LiteLLM behind a port)](llm-provider-abstraction.md) | ✅ | `adapters/llm/` | 006 |
| [Model tiering (small vs large model)](llm-provider-abstraction.md) | ✅ | `adapters/llm/` | 003 |
| [Cost/token logging as a first-class NFR](llm-provider-abstraction.md) | ✅ | `adapters/llm/logging.py` | 005, 006 |
| [Tool calling (function calling)](tool-registry-scopes.md) | ✅ | `agents/tools/registry.py` | 008 |
| [Least-privilege tool scopes](tool-registry-scopes.md) | ✅ | `agents/tools/registry.py` | 004 |
| [Structured outputs + bounded repair loop](chat-tool-loop.md) | ✅ | `agents/chat/engine.py` | 008 |
| [SSE streaming](sse-chat-ui.md) | ✅ | `api/routers/chat.py` | 003 |
| [Conversation memory (Redis-backed)](sse-chat-ui.md) | ✅ | `adapters/session_redis.py` | — |
| [Prompt versioning (`/prompts`)](prompt-versioning-caching.md) | ✅ | `prompts/`, `agents/prompts.py` | 006 |
| [Prompt caching (Gemini implicit / Anthropic explicit)](prompt-versioning-caching.md) | ✅ | `prompts/`, `adapters/llm/` | 003, 007 |
| [Streaming chat UI (EventSource)](sse-chat-ui.md) | ✅ | `api/templates/chat.html` | 003 |
| [OpenTelemetry tracing](observability-otel.md) | ✅ | `adapters/observability/` | 005 |
| [Langfuse LLM telemetry (documented hook)](observability-otel.md) | ✅ | `adapters/observability/llm_tracing.py` | 005 |
| [Golden-set evals + eval-gated CI](evals-eval-gated-ci.md) | ✅ | `evals/`, `.github/workflows/ci.yml` | 006 |
| [OIDC / JWT auth (demo stub)](auth-ratelimit.md) | ✅ | `api/security.py`, `adapters/auth.py` | 004 |
| [Rate limiting & cost-DoS defense](auth-ratelimit.md) | ✅ | `adapters/ratelimit.py` | 004 |

## Phase 2 — Retrieval (F3: Tier-2 KB + contextual RAG)

| Concept | Status | Code entry point | ADR |
|---|---|---|---|
| Event-driven ingestion & replayability (Kafka in Phase 3) | ⬜ | `agents/ingestion/pipeline.py` | 001 |
| [PDF parsing & document handling](contextual-retrieval.md) | ✅ | `agents/ingestion/parse.py` | — |
| [Prompt-injection defense at ingestion (data ≠ instructions)](auth-ratelimit.md) | ✅ | `agents/ingestion/parse.py` | 004 |
| [LLM-as-extractor → Tier-2 knowledge base](fact-extraction-kb.md) | ✅ | `agents/ingestion/facts.py` | 002 |
| [Validation before state mutation](fact-extraction-kb.md) | ✅ | `agents/ingestion/facts.py` | 008 |
| [Chunking strategies](contextual-retrieval.md) | ✅ | `agents/ingestion/chunk.py` | 007 |
| [Anthropic Contextual Retrieval](contextual-retrieval.md) | ✅ | `agents/ingestion/contextualize.py` | 007 |
| [Embeddings & pgvector HNSW index](embeddings-vectorstore.md) | ✅ | `adapters/vectorstore/`, `adapters/embeddings/` | 003 |
| [Hybrid search (BM25 + vector, parallel + RRF)](hybrid-retrieval-rerank.md) | ✅ | `adapters/vectorstore/chunks.py` | 003 |
| [Reranking (top-20 → top-5)](hybrid-retrieval-rerank.md) | ✅ | `adapters/rerank.py` | 003 |
| [Grounded citations & out-of-corpus refusal](rag-synthesis-citations.md) | ✅ | `agents/rag/synthesize.py` | 002, 004 |
| [Retrieval metrics (recall@k, measured before/after)](contextual-retrieval.md) | ✅ | `evals/retrieval.py` | 007 |

## Phase 3 — MCP + agents (F4 MCP servers + F5 Kafka agents + .NET)

| Concept | Status | Code entry point | ADR |
|---|---|---|---|
| [MCP protocol & third-party tool schema design](mcp-servers.md) | ✅ | `mcp_servers/` | — |
| [Agent runtime as a persisted state machine](agent-runtime-adr008.md) | ✅ | `agents/runtime/machine.py` | 008 |
| [Bounded autonomy — four budgets](agent-runtime-adr008.md) | ✅ | `agents/runtime/budgets.py` | 008 |
| [Tool-failure taxonomy](agent-runtime-adr008.md) | ✅ | `agents/runtime/errors.py` | 008 |
| [Idempotency keys & consumer dedupe](agent-runtime-adr008.md) | ✅ | `agents/runtime/idempotency.py` | 008 |
| [Workflow vs. agent decision framework](news-watcher-workflow.md) | ✅ | `agents/watchers/` | 008 |
| [LLM-as-classifier at scale (materiality)](news-watcher-workflow.md) | ✅ | `agents/watchers/news.py` | 008 |
| [Event-driven architecture & replayability](news-watcher-workflow.md) | ✅ | `adapters/eventbus.py` | 001 |
| [Semantic Kernel (.NET) polyglot service](dotnet-semantic-kernel.md) | ✅ | `dotnet/CorpActionsWatcher/` | 001 |
| [Cross-language distributed tracing (Python→Kafka→.NET)](dotnet-semantic-kernel.md) | ✅ | `dotnet/` | 005 |

## Phase 4 — Orchestration + hardening (F6 router + F8 guardrails/evals)

| Concept | Status | Code entry point | ADR |
|---|---|---|---|
| [Router agent (intent → cheapest capable path)](router-orchestrator.md) | ✅ | `agents/orchestrator/router.py` | 002 |
| [Reasoning-trace panel (explainability UX)](sse-chat-ui.md) | ✅ | `api/templates/chat.html` | 005 |
| [The one true agentic loop (multi-step research)](router-orchestrator.md) | ✅ | `agents/orchestrator/research.py` | 008 |
| [Context-window management (compaction)](agent-runtime-adr008.md) | ✅ | `agents/orchestrator/research.py` | 008 |
| [Advice-refusal & injection guardrails](guardrails-semantic-cache.md) | ✅ | `domain/guardrails.py` | 004 |
| [Layered advice guardrail (keywords → decision model → output check)](guardrails-semantic-cache.md) | ✅ | `adapters/classifier/`, `agents/orchestrator/turn.py` | 010 |
| [Semantic cache (epoch-keyed, TTL by data class)](guardrails-semantic-cache.md) | ✅ | `adapters/cache/semantic.py` | 003 |
| [Latency engineering & SLOs](guardrails-semantic-cache.md) | ✅ | `adapters/observability/slo.py` | 003, 005 |
| [Trajectory evals & chaos drills](agent-runtime-adr008.md) | ✅ | `tests/agents/test_research_agent.py` | 008 |
| [Agent harness: checkpoint / resume / replay](agent-harness-loop-engineering.md) | ✅ | `agents/runtime/store.py`, `agents/orchestrator/research.py` | 008 |
| [Human-in-the-loop approvals (ESCALATED)](agent-harness-loop-engineering.md) | ✅ | `agents/runtime/approvals.py`, `api/routers/agent_admin.py` | 008 |
| [Code Mode for MCP (typed API + capability-safe sandbox)](code-mode-mcp.md) | ✅ | `agents/codemode/` | 009 |
| [Explainable AI pipeline (teaching UI + offline mode)](explainable-demo-ui.md) | ✅ | `agents/orchestrator/turn.py`, `api/static/app.js` | 002, 005, 008 |

## Phase 5 — Polish (F7 voice + F10 hosting/IaC)

| Concept | Status | Code entry point | ADR |
|---|---|---|---|
| [Multimodal voice pipeline (STT/TTS)](voice-pipeline.md) | ✅ | `api/templates/chat.html` | — |
| [Ticker disambiguation UX](voice-pipeline.md) | ✅ | `domain/disambiguation.py` | — |
| [Infrastructure as Code (Terraform)](iac-terraform.md) | ✅ | `infra/`, `Dockerfile` | 006 |
| [Eval-gated deployment (end-to-end CI/CD)](iac-terraform.md) | ✅ | `.github/workflows/` | 006 |
