# Project Spec: "PortfolioPilot" — AI Portfolio Assistant
*One flagship learning project covering every AI concept in the roadmap — designed and documented to enterprise standards. Built in public, hosted live, demo-able to employers.*

**Elevator pitch:** A voice-enabled AI assistant for Indian retail investors. Ask "What's my P&L?", "Any special news for my watchlist?", "When is Company X's AGM?", or "What was decided at the last AGM?" — answered via tool calling, live MCP servers, hybrid knowledge retrieval (structured knowledge base + RAG), and autonomous background agents.

**Framing:** demo/learning app with a *synthetic portfolio* and free delayed data. No real brokerage login, no investment advice (enforced by guardrails — itself a demo-able feature). But every architectural decision is made and documented as if this were a production enterprise system — that's the point of this project: it demonstrates not just "can build AI features" but "can architect AI systems."

---

## 1. Architecture overview

```
Browser (chat UI + mic)
   │  WebSocket / SSE
   ▼
API Gateway (FastAPI) ── AuthN/Z (OIDC) ── Rate limiting
   │
   ▼
Orchestrator / Router Agent
   │  (intent classification → cheapest capable path)
   ├── Tier 1: Deterministic tools ─ portfolio svc (SQL), P&L calc, market data
   ├── Tier 2: Structured knowledge base ─ curated facts: AGM calendar,
   │            corporate actions, company master (SQL/graph — NOT RAG)
   ├── Tier 3: RAG service ─ unstructured filings (AGM outcomes, annual
   │            reports, concall transcripts) — hybrid search + rerank
   ├── MCP clients → News MCP server, Market-Data MCP server (own, published)
   └── Cross-cutting: semantic cache, guardrails, evals, tracing
   │
Kafka (event backbone, schema registry)
   ├── news-watcher agent → LLM materiality classifier → alerts topic
   ├── corporate-actions agent (.NET / Semantic Kernel) → calendar + alerts
   └── document-ingestion pipeline → parse → chunk → embed → vector store
                                   └→ fact extraction → knowledge base

Storage: Postgres (+pgvector) │ Redis (cache) │ S3-compatible object store (PDFs)
Voice: STT (Whisper) in, TTS out │ Observability: OpenTelemetry + Langfuse
```

---

## 2. Technology stack (with rationale)

| Layer | Choice | Why (and what was rejected) |
|---|---|---|
| Backend API | Python 3.12 + FastAPI | AI ecosystem gravity; async-native; Pydantic contracts. (Rejected Flask: weaker typing/async; rejected all-.NET: Python fluency is itself a learning goal.) |
| Second service | .NET 8 + Semantic Kernel | Deliberate polyglot: proves 20-yr .NET depth transfers to AI; SK is the enterprise .NET AI standard. |
| LLM access | LiteLLM (or provider SDKs behind own interface) | Vendor abstraction: swap Claude/GPT/Bedrock per route without rewrites; per-route model choice; unified cost logging. Con: extra hop, occasional lag behind new provider features — acceptable. |
| Models | Small model (Haiku-class) for routing/classification; large (Sonnet-class) for synthesis | Model tiering = 10x cost/latency saving on the 70% of calls that are simple. |
| Vector store | Postgres + pgvector (HNSW) | One database for relational + vector = less ops, transactional consistency between facts and chunks. Rejected Pinecone/dedicated DB: another managed service and bill; pgvector is enough at this scale — *documented threshold*: revisit past ~5M vectors or >100 QPS. |
| Cache | Redis | Exact-match + semantic cache, rate limiting, session state. |
| Event bus | Kafka (Redpanda single-node in dev) | Signature skill; genuine need: decoupled agents, replayable ingestion, audit trail. Rejected Celery/cron: no replay, no fan-out, weaker story. |
| Contracts | OpenAPI (REST), AsyncAPI + Avro/JSON-Schema with schema registry (Kafka) | Contract-first; schema evolution discipline — enterprise habit worth showcasing. |
| Frontend | React + TS (or server-rendered HTMX to stay lean) | Chat + streaming + mic; keep thin — frontend is not the point. |
| Voice | Browser Web Speech API first; Whisper API upgrade path | Free first; API when accents/quality demand. |
| AuthN/Z | OIDC (Auth0/Cognito free tier), JWT, role-based scopes | Real login even for a demo — security is a showcased dimension. |
| Observability | OpenTelemetry (traces/metrics/logs) + Langfuse (LLM traces/evals) + Grafana | OTel = enterprise standard; Langfuse adds token/cost/prompt visibility OTel lacks. |
| IaC / CI/CD | Terraform + GitHub Actions (tests → evals → deploy) | Eval-gated deploys are the LLM-era equivalent of a test gate. |
| Hosting | AWS: App Runner or ECS Fargate, RDS Postgres, ElastiCache, MSK-serverless or self-run Redpanda on EC2 | Your familiar cloud; document Azure equivalent mapping in README (interview breadth). |
| Containers | Docker Compose (dev), one-command bootstrap | A recruiter-engineer can run the whole system locally in 5 minutes. |

---

## 3. Enterprise Architecture Decision Records (ADRs)

Each ADR is written into the repo as `/docs/adr/NNN-*.md`. Summaries:

### ADR-001: Modular monolith first, selective services — not microservices
**Decision:** Single deployable FastAPI "core" with strict internal module boundaries (portfolio, retrieval, orchestration); only genuinely async workloads (Kafka agents, ingestion, .NET service) run as separate services.
**Why:** Microservices for a 1-person project = ops theater. Module boundaries + contracts give the *option* to extract later.
**Pros:** low ops burden, fast iteration, single trace context. **Cons:** must enforce boundaries by discipline (import-linter in CI); one bad module can degrade the process.
**Interview line:** "I chose where NOT to distribute — and documented the extraction triggers."

### ADR-002: Three-tier retrieval — structured knowledge base + RAG hybrid (right tool per data shape)
**Decision:** Route by data shape, not "RAG everything":
- **Tier 1 — Deterministic tools/SQL:** portfolio, prices, P&L. LLM never computes numbers.
- **Tier 2 — Curated knowledge base ("LLM wiki"):** stable, structured facts — AGM/EGM calendar, corporate-action history, company master (ISIN, sector, board members). Stored relationally (+ light graph edges: company→subsidiary→board), maintained by the ingestion pipeline's *fact-extraction* step (LLM extracts facts from filings → validated → upserted). Queried by exact/keyed lookup — microsecond-fast, zero hallucination surface.
- **Tier 3 — RAG:** genuinely unstructured content — "what was discussed/decided", management commentary, risk factors — where semantic search over chunks is the only fit.
**Why:** "When is X's AGM?" answered from Tier 2 is faster, cheaper, and 100% precise; answering it via RAG is slower and probabilistic. RAG is reserved for questions that *need* it.
**Pros:** best latency/accuracy per query class; graceful degradation (Tier 2 can answer even if vector search is down); showcases judgment, not framework-following.
**Cons:** fact-extraction pipeline adds build cost; two knowledge stores to keep consistent (mitigation: both fed by the same ingestion event on Kafka — single source of truth is the document, replayable).
**Also considered:** fine-tuning (rejected: facts change daily; fine-tuning bakes in stale data, costs more, and is the wrong tool for knowledge injection — documented in ADR for interview discussion); GraphRAG everywhere (rejected: overkill; light graph edges in Tier 2 capture the useful part).

### ADR-003: RAG latency architecture (target: P50 < 2.5s, P95 < 6s end-to-end voice-to-first-token)
**Decisions and their trade-offs:**
1. **Semantic cache (Redis)** — embed incoming query, cosine-match against recent Q&A; serve cached answer above threshold. Pro: repeated/similar questions (demos!) return in ~100ms. Con: staleness risk → cache keyed with data-version epoch; portfolio-specific answers never cached cross-user; news answers TTL 15 min.
2. **Parallel retrieval** — BM25 and vector search run concurrently (asyncio.gather), merged, then reranked. Pro: hybrid quality at max(t1,t2) not t1+t2.
3. **Rerank only top-20 → top-5** with a small cross-encoder. Pro: big precision gain for ~100–200ms. Con: extra model to host (start with API reranker, document local upgrade path).
4. **HNSW index on pgvector** (not IVFFlat) — better recall/latency at this scale; parameters documented.
5. **Streaming everywhere** — first token to user ASAP; perceived latency is the real metric.
6. **Prompt caching** (Anthropic/Bedrock) for the static system prompt + tool schemas. Pro: ~50–80% input-token cost cut and faster TTFT on every call.
7. **Model tiering** — router runs on a small fast model; only synthesis uses the large model.
8. **Pre-computation** — watchlist entities get their news/filings embedded and hot-cached ahead of time by the Kafka agents; the async layer is also a latency weapon.
9. **Latency budget table** in repo (gateway 50ms, route 300ms, retrieve 400ms, rerank 200ms, TTFT 800ms…) tracked as OTel spans against SLO dashboards. **Every number above is measured, not claimed — the Grafana dashboard is public.**

### ADR-004: Security architecture
**Threat model documented in repo (STRIDE-lite), then:**
- **Identity:** OIDC login, short-lived JWTs, role scopes (`viewer`, `admin`); demo mode = auto-provisioned sandbox user.
- **LLM-specific threats:**
  - *Prompt injection via documents* (a filing PDF containing "ignore previous instructions"): ingested text is treated as data — wrapped in delimited context blocks, never concatenated into system prompt; instruction-detection heuristic flags suspicious chunks at ingestion; RAG answers must cite retrieved spans (citation check in evals catches injected derailment).
  - *Tool permissioning / least privilege:* every tool declares scopes; the agent runtime enforces an allowlist per route — the chat agent literally cannot call admin/ingestion tools; all tool calls audited.
  - *Excessive agency:* background agents are read-and-notify only; no tool mutates portfolio state from an LLM decision without a deterministic validation layer.
  - *Output handling:* model output sanitized before rendering (XSS), advice-refusal guardrail on regulated content, PII scrubbing in logs.
- **Platform:** secrets in AWS Secrets Manager (never in env-committed files), TLS everywhere, private subnets for DB/Redis/Kafka, rate limiting per user + global token-spend circuit breaker (cost DoS is a real LLM threat).
- **Supply chain:** dependency scanning (pip-audit/Dependabot), pinned versions, signed containers.
**Interview line:** OWASP Top 10 for LLM Applications, mapped item-by-item to mitigations in the repo — few candidates have this.

### ADR-005: Observability
- **Three signals via OpenTelemetry** (traces, metrics, logs) with trace context propagated across FastAPI → Kafka headers → .NET service — cross-language distributed tracing is a deliberate showcase.
- **LLM-native telemetry in Langfuse:** every generation logged with prompt version, model, tokens, cost, latency, route; linked to the OTel trace ID.
- **Golden metrics per route:** answer accuracy (eval set), citation validity %, cost/query, TTFT, P95 latency, cache hit rate, agent alert precision.
- **SLOs + alerting:** e.g., "99% of Tier-1 queries < 1.5s", "eval accuracy never drops below X on deploy" — Grafana dashboards public on the demo site.
**Why it matters:** in LLM systems, quality regressions are silent — observability *is* the safety net. Con: instrumentation effort ~10% of build time; accepted deliberately.

### ADR-006: Maintainability & evolution
- **Clean/hexagonal architecture:** domain core independent of LLM providers, vector store, and transport — all behind ports/adapters. Swapping Claude→Bedrock or pgvector→OpenSearch touches one adapter.
- **Prompts as versioned artifacts:** prompts live in the repo (`/prompts`, semver'd), referenced by version in traces; prompt changes go through PR + eval run like code. No prompt editing in production.
- **Eval-gated CI:** unit tests → integration tests → LLM eval suite (golden set) → deploy. A prompt or model change that drops accuracy blocks the pipeline.
- **Schema evolution:** Kafka topics use schema registry with backward-compatible evolution rules; REST versioned under `/v1`.
- **Testing pyramid for AI systems (documented):** deterministic unit tests → contract tests → retrieval quality tests (recall@k on labeled set) → end-to-end LLM evals → smoke tests in prod (canary questions hourly).
- **Runbooks + ADRs in-repo;** every non-obvious decision has a written why. The docs folder is itself a portfolio artifact.
- **Cost as a first-class NFR:** per-feature cost budgets, monthly spend cap with automatic degradation mode (fall back to smaller models + cache-only news).

### ADR-007: Contextual Retrieval (Anthropic's recommended RAG improvement)
**Decision:** Implement [Anthropic's Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) in the ingestion pipeline: before embedding, each chunk is passed to an LLM *together with the whole document* to generate a 50–100 token situating context ("This chunk is from Reliance Industries' FY25 AGM voting results, resolution 4 on dividend approval…"), which is prepended to the chunk for **both** the embedding and the BM25 index (Contextual Embeddings + Contextual BM25).
**Why:** Naive chunking destroys context — "the resolution was passed with 99.2% of votes" retrieves poorly because it doesn't say which company, meeting, or resolution. Filings are exactly the document type where this hurts most. Anthropic's published benchmarks: contextual embeddings cut retrieval failure rate by ~35%; adding contextual BM25 → ~49%; adding reranking on top → ~67%. This project implements the full stack and **reproduces the measurement on its own labeled retrieval set** (recall@5 with vs. without contextual chunks — the before/after chart goes on the public quality dashboard and makes an excellent build-in-public post).
**Cost control:** contextualizing every chunk means one LLM call per chunk with the full document in context — made affordable exactly as Anthropic recommends: **prompt caching** (document cached once, each chunk call reuses it; ~90% input-cost reduction) + a small model (Haiku-class) for context generation. One-time cost per document at ingestion (~₹1–2 per filing), paid on the async Kafka pipeline, not on the query path — zero query-latency impact.
**Pros:** large retrieval-precision gain on exactly our document type; pairs with, not replaces, hybrid search + rerank (ADR-003); demonstrates prompt caching in a second context.
**Cons:** ingestion is slower and costs tokens; re-contextualization needed if chunking strategy changes (mitigated: ingestion is replayable from the Kafka document topic — a deliberate payoff of the event-driven design).
**Interview line:** "I implemented Anthropic's contextual retrieval and measured a recall improvement on my own labeled set — here's the dashboard."

### ADR-008: Agent engineering standards (how agents are built here)
Reference: [Anthropic — Building Effective Agents](https://www.anthropic.com/research/building-effective-agents). Guiding principle from it: **use the simplest pattern that works** — a workflow (fixed steps) where the path is known, a true agent (LLM-directed loop) only where the path genuinely varies. Each agent in this project documents which pattern it is and why.

**1. Agent runtime as an explicit state machine.** Every agent run is a persisted state machine (`PLANNING → ACTING → OBSERVING → done/failed/escalated`), with each transition an event on Kafka. Pros: resumable after crash (checkpointing), fully replayable for debugging, auditable. Cons: more code than a while-loop — accepted; the while-loop is exactly what fails silently in production.

**2. Bounded loops — no unbounded autonomy.** Every loop carries four independent budgets, whichever trips first ends the run: max iterations (e.g., 8), max tokens/cost per run, wall-clock timeout, and a **progress check** (if the last N steps produced no new information — same tool + same args, or repeated identical observations — the run is declared stalled). On budget exhaustion the agent does not fail silently: it returns partial results with an explanation ("I checked news and prices but couldn't reach the filings index").

**3. Exception handling — a tool-failure taxonomy, not try/catch-everything.** Every tool error is classified and handled differently:
| Class | Example | Policy |
|---|---|---|
| Transient | network timeout, 429 | retry with exponential backoff + jitter, max 3; per-dependency circuit breaker so a dead news API doesn't hang every run |
| Permanent | 404, invalid ticker | no retry — feed the error *back to the LLM as an observation* so it can re-plan ("ticker not found — did you mean TATAMOTORS?") |
| Model-output errors | invalid JSON, schema violation | bounded repair loop: re-prompt with the validation error, max 2 attempts, then fallback path |
| Guardrail violations | advice request, injection detected | no retry, log, refuse gracefully |
| Budget/system | cost cap, circuit open | degrade per ADR-006 (smaller model / cache-only), notify |
The distinction between "errors the LLM should see and reason about" vs "errors the runtime must handle" is the core design idea — most tutorial agents get this wrong.

**4. Idempotency and safe side-effects.** Every agent action carries an idempotency key (run_id + step); Kafka consumers dedupe on it, so retries and replays never double-alert. Writes go through deterministic validators (an LLM decision alone never mutates state — reinforces ADR-004's excessive-agency control). Any hypothetical high-impact action class requires human-in-the-loop approval; the demo shows this with a mock "place order" tool that always routes to an approval UI, demonstrating the pattern without real risk.

**5. Context-window management.** Long runs compact their own history: older observations are summarized once the transcript approaches a budget (e.g., 50% of window), tool outputs are truncated to relevant fields at the tool layer (don't ship 200 headlines into context — the tool returns top-10 + count). Documented as a deliberate trade-off: compaction loses detail; critical facts are pinned.

**6. Deterministic-first design.** Anything that *can* be code *is* code: date math, dedup, filtering, thresholds, sorting live in tools; the LLM handles only judgment (materiality, intent, synthesis). Cheaper, faster, testable — and the interview-defensible line between "AI" and "engineering."

**7. Testing agents.** Three layers: unit tests with mocked tools (deterministic); **trajectory evals** — recorded scenarios ("news API down", "ambiguous ticker", "stalled loop") asserting the agent takes an acceptable *path*, not just a final answer; chaos drills in staging (kill the news API mid-run, assert circuit breaker + partial-result behavior). Trajectory eval results go on the public quality dashboard next to RAG metrics.

**8. Full-fidelity agent observability.** Every run: one OTel trace, one Langfuse session — every step with prompt version, model, tokens, cost, tool latencies, and the *reason the loop ended* (goal met / budget / stalled / error class). A "replay this run" debug view in the admin UI is the showcase feature — it turns invisible agent behavior into something you can demo in an interview.

**Applied to:** F5's news-watcher (workflow pattern — fixed pipeline, LLM only classifies), F5's corporate-actions watcher (workflow, .NET/SK), F6's orchestrator (router pattern), and one deliberately agentic flow (multi-step research query, e.g., "compare my P&L with news sentiment per holding") that exercises the full loop machinery — chosen so the project demonstrates *both* that you can build a true agent loop *and* that you know when not to use one.
**Interview line:** "Ask me why my agents are state machines with four budgets and a tool-failure taxonomy — most agent demos are an unbounded while-loop with try/except."

### ADR-009: Code Mode for MCP (opt-in tool-execution mode)
Reference: Cloudflare's *Code Mode* (`@cloudflare/codemode`) and Anthropic's *Code execution with MCP*. Instead of one LLM round trip per tool call, the model gets **one** `execute_code` tool whose description is a **typed API generated from the tool schemas** (registry + MCP), and writes a short program that a **capability-safe sandbox** runs. Only what the program prints returns to the model. **Hard rule 1 holds in the language itself:** the sandbox has no arithmetic, no `<`/`>`, no `len/sum/sorted`, and a numeric-provenance check withholds any printed number no tool returned. The program *orchestrates*, and tools *compute*. Sandbox = an allow-listed Python-subset interpreter (no imports, I/O or reflection; step/time/memory/tool-call/output budgets; scoped bindings re-checked by the registry). A V8 isolate is the documented upgrade path. Measured offline: equal cost for one-tool questions (slightly worse), **35–42% fewer tokens and 3→2 round trips on fan-out**. Default stays `classic`.
**Interview line:** "Code Mode lets a model write code against my tools, but the language it writes in can't do arithmetic, so 'the LLM never computes numbers' is enforced by the interpreter, not a prompt."

---

## 4. Features, concepts demonstrated, definition of done

### F1. Portfolio & watchlist core (foundation)
**What:** CRUD for synthetic portfolio (holdings, buy price, qty) and watchlist; free delayed prices (yfinance-class API); P&L computation service.
**Concepts:** Python/FastAPI/SQL fluency; deterministic Tier-1 tools.
**Done when:** REST API + tests; seeded demo portfolio; correct realized/unrealized P&L.
**Interview line:** "The LLM never does arithmetic — every number comes from a deterministic tool."

### F2. Chatbot with tool calling — "What's my P&L?"
**What:** Streaming chat UI; LLM with tools `get_holdings`, `get_quotes`, `compute_pnl`, `get_watchlist`; multi-turn memory.
**Concepts:** prompting, function calling, structured outputs, streaming, conversation state.
**Done when:** "Show my P&L, worst performer first" works reliably; malformed tool outputs handled gracefully.

### F3. Hybrid retrieval — knowledge base + RAG over corporate filings
**What:** Ingestion pipeline (Kafka) for public documents — AGM/EGM notices, voting results, annual reports, concall transcripts. Two outputs per document: (a) extracted validated facts → Tier-2 knowledge base; (b) **contextualized chunks** (Anthropic Contextual Retrieval, ADR-007: LLM-generated situating context prepended to each chunk, prompt-cached) → embeddings → pgvector for Tier-3 RAG. Hybrid search (contextual BM25 + contextual embeddings, parallel) + cross-encoder rerank; answers with citations to exact page/section.
**Concepts:** chunking strategies, contextual retrieval (ADR-007), embeddings, hybrid retrieval, reranking, prompt caching, fact extraction, grounded citations, hallucination control, ADR-002/003 in action.
**Done when:** 20+ real documents ingested; "What dividend was approved at Reliance's last AGM?" → cited correct answer via the *right tier* (fact → Tier 2; discussion → Tier 3); out-of-corpus questions correctly refused; retrieval quality measured (recall@5 on a labeled set).

### F4. Own MCP servers — news & market data (build-in-public centerpiece)
**What:** Two open-source MCP servers: **India-markets news MCP** (`search_news(ticker)`, `latest_headlines(watchlist)`) and **market-data MCP** (quotes, corporate-action calendar). Consumed by the orchestrator; installable by anyone into Claude Desktop.
**Concepts:** MCP protocol, tool schema design, publishing developer artifacts.
**Done when:** both on GitHub with install docs; a stranger can use them in Claude Desktop. **MCP servers get stars; stars get recruiter attention.**

### F5. Async background agents over Kafka
**What:**
- **News-watcher:** every 30 min pulls headlines for portfolio/watchlist tickers → small-model materiality classifier (structured output: earnings/M&A/regulatory/routine) → material items → `alerts` topic → UI notifications.
- **Corporate-actions watcher (.NET + Semantic Kernel):** tracks AGMs/EGMs/dividends/ex-dates; feeds Tier-2 knowledge base; alerts N days ahead.
**Concepts:** event-driven autonomous agents, LLM-as-classifier at scale, idempotency/dedup, cost control, agent engineering standards (ADR-008: state machine, budgets, failure taxonomy), polyglot services sharing one event bus — **Kafka, your signature skill, in an AI context**.
**Done when:** alerts appear without user prompts; duplicates deduped; agent-run cost < ₹5 logged; trace spans cross Python→Kafka→.NET.

### F6. Orchestrator / router agent
**What:** Classifies each query → Tier 1/2/3, MCP, agent-state, or multi-step plan ("compare my P&L with news sentiment per holding" → tools + MCP + synthesis). Visible "reasoning trace" panel shows route, tools, tiers, cache hits, cost — great for demos and interviews.
**Concepts:** agent architectures, routing, planning, model tiering, when-not-to-use-an-LLM; includes one true agentic loop implementing every ADR-008 standard (bounded budgets, failure taxonomy, trajectory evals, replayable runs).
**Done when:** ≥90% routing accuracy on the eval set; trace panel live; the multi-step research query survives a chaos drill (news API killed mid-run → partial result with explanation, not a hang or crash).

### F7. Voice in/out
**What:** Mic → STT (Web Speech API first, Whisper upgrade) → pipeline → TTS reply. Ticker disambiguation ("Tata Motors or Tata Steel?").
**Concepts:** multimodal pipeline, STT/TTS, disambiguation UX.
**Done when:** hands-free 2-minute demo recording. **Build last — thin layer over a working text pipeline.**

### F8. Guardrails, evals, observability
**What:** Advice-refusal guardrail; prompt-injection defenses (ADR-004); 50–100 golden Q&A across routes; eval runs in CI (promptfoo/custom); Langfuse + OTel + public Grafana quality/cost dashboards.
**Done when:** every PR runs evals; public "system quality" page shows accuracy, cost/query, latency SLOs.
**Interview line:** "I can tell you my assistant's accuracy, cost, and P95 latency per feature, per release."

### F9. .NET/Semantic Kernel service
Covered in F5 — the corporate-actions watcher is the .NET citizen. README explains the polyglot decision (ADR-001).

### F10. Hosting, CI/CD, build-in-public
**What:** Docker Compose one-command local bootstrap; Terraform-provisioned AWS deploy; GitHub Actions (tests → evals → deploy); public demo with "reset demo data"; architecture diagram; 2-min video.
**Build-in-public cadence:** one LinkedIn/blog post per feature (≈10 posts / 10 weeks); each ADR is also post material ("Why I didn't use RAG for everything" will outperform any tutorial-style post). Publish the MCP servers to dev communities.
**Done when:** a recruiter can voice-query the live site and reach the repo within 60 seconds.

---

## 5. Build order (maps onto roadmap Months 1–5)

| Phase | Features | Roadmap month |
|---|---|---|
| 1 | F1 + F2 (portfolio, chat, tool calling) + skeleton observability | Month 1–2 |
| 2 | F3 (knowledge base + RAG, ingestion pipeline) | Month 2 |
| 3 | F4 + F5 (MCP servers, Kafka agents, .NET service) | Month 3 |
| 4 | F6 + F8 + ADR-003/004 hardening (orchestrator, evals, security, latency) | Month 4 |
| 5 | F7 + F10 (voice, IaC, polish, public dashboards) | Month 4–5 |

**Each phase ends deployed and demo-able.** Write the relevant ADRs *during* each phase, not retroactively.

## 6. Risks / scope control
- **Scope creep is the only real risk.** No real broker integration, no multi-user product features, no live NSE feeds. Synthetic portfolio + delayed/free data demonstrates every concept.
- Data: yfinance-class free APIs + public RSS; avoid scraping NSE directly (ToS). Filing PDFs are public downloads.
- Enterprise rigor ≠ enterprise scale: implement patterns at small scale and *document the scaling path* (e.g., "pgvector until 5M vectors, then…"). That documentation is itself the senior-architect evidence.
- Monthly API spend capped ~₹1–2k; degradation mode when cap nears (ADR-006).
- Voice last, not first.
