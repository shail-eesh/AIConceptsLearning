# PRD — PortfolioPilot: AI Portfolio Assistant

| | |
|---|---|
| Status | Draft v1.0 |
| Owner | Shailesh Shahane |
| Date | 2026-07-06 |
| Related | `docs/ARD.md`, `docs/adr/`, `PortfolioPilot_Project_Spec.md` (master spec) |

## 1. Purpose & vision
A voice-enabled AI assistant for Indian retail investors that answers portfolio questions ("What's my P&L?"), watches news and corporate actions autonomously, and answers questions grounded in real corporate filings (AGM notices, annual reports, concall transcripts) with citations.

**This is a learning/portfolio project, engineered to enterprise standards.** Dual objective:
1. **Learning:** cover every core GenAI engineering concept (tool calling, hybrid RAG, contextual retrieval, MCP, agents, evals, guardrails) hands-on.
2. **Career:** a live, demo-able system + public repo + build-in-public content proving AI Solutions Architect capability.

## 2. Non-goals (explicit)
- No real brokerage integration, order placement, or money movement (a *mock* order tool exists only to demo human-in-the-loop approval).
- No investment advice — guardrail-enforced refusal.
- No real-time market data (free delayed data only), no NSE scraping.
- No multi-tenant product features beyond demo sandbox users.

## 3. Users
- **P1 — Demo visitor (recruiter/hiring manager/engineer):** lands on site, talks to the assistant, inspects reasoning trace + quality dashboards, reaches GitHub in <60s.
- **P2 — The builder (me):** uses the project to learn; every feature maps to a concept.
- **P3 — Developer community:** installs the open-source MCP servers into their own Claude Desktop.

## 4. Functional requirements (by feature)

### F1. Portfolio & watchlist core
- FR1.1 CRUD synthetic portfolio (holdings: ticker, qty, buy price, date) and watchlist.
- FR1.2 Delayed quotes from free API; FR1.3 deterministic realized/unrealized P&L service.

### F2. Conversational assistant (tool calling)
- FR2.1 Streaming chat with multi-turn memory.
- FR2.2 Tools: `get_holdings`, `get_quotes`, `compute_pnl`, `get_watchlist`; LLM never computes numbers itself.

### F3. Hybrid retrieval (knowledge base + RAG)
- FR3.1 Ingest public filings (AGM/EGM notices, voting results, annual reports, transcripts) via Kafka pipeline.
- FR3.2 Fact extraction → Tier-2 structured knowledge base (AGM calendar, corporate actions, company master).
- FR3.3 Contextual chunks (ADR-007) → embeddings → pgvector; hybrid search (contextual BM25 + vector) + rerank.
- FR3.4 Answers cite exact source page/section; out-of-corpus questions are refused, not hallucinated.

### F4. Open-source MCP servers
- FR4.1 News MCP: `search_news(ticker)`, `latest_headlines(watchlist)`.
- FR4.2 Market-data MCP: quotes, corporate-action calendar.
- FR4.3 Installable by third parties into Claude Desktop; published on GitHub.

### F5. Autonomous background agents (Kafka)
- FR5.1 News-watcher: scheduled pull → LLM materiality classification (structured output) → `alerts` topic → UI notifications.
- FR5.2 Corporate-actions watcher (.NET + Semantic Kernel): AGM/dividend/ex-date calendar + advance alerts.
- FR5.3 Alerts deduped (idempotency keys); per-run cost logged.

### F6. Orchestrator / router
- FR6.1 Route each query: Tier-1 tools / Tier-2 KB / Tier-3 RAG / MCP / agent state / multi-step plan.
- FR6.2 Visible reasoning-trace panel (route, tools, tiers, cache hits, cost).
- FR6.3 One true agentic loop (multi-step research query) implementing all ADR-008 standards.

### F7. Voice
- FR7.1 Mic input → STT → pipeline; TTS reply. FR7.2 Ticker disambiguation dialog.

### F8. Guardrails, evals, observability
- FR8.1 Advice-refusal + prompt-injection defenses (ADR-004).
- FR8.2 Golden eval set (50–100 Q&A) run in CI; deploys blocked on regression.
- FR8.3 Public quality dashboard: accuracy, citation validity, cost/query, latency, cache hit rate, agent trajectory results.

## 5. Non-functional requirements
| NFR | Target | Ref |
|---|---|---|
| Latency | P50 < 2.5s, P95 < 6s voice-to-first-token; Tier-1 P99 < 1.5s | ADR-003 |
| Retrieval quality | recall@5 measured; contextual-retrieval before/after published | ADR-007 |
| Security | OIDC auth, least-privilege tools, OWASP LLM Top-10 mapped | ADR-004 |
| Observability | OTel traces across Python→Kafka→.NET; Langfuse per-generation | ADR-005 |
| Cost | ≤ ₹2k/month API spend; auto-degradation at cap | ADR-006 |
| Agent safety | 4 loop budgets; no LLM-only state mutation; HITL for high-impact | ADR-008 |
| Maintainability | eval-gated CI, versioned prompts, ADRs in repo | ADR-006 |

## 6. Success metrics
- All 5 phases deployed & demo-able (each phase independently demoable).
- Eval accuracy ≥ target on golden set; routing accuracy ≥ 90%; chaos drill passes.
- Recruiter path: live voice demo → GitHub repo in < 60 seconds.
- Build-in-public: ~10 posts (1/feature) + 2 MCP servers published.

## 7. Release plan
Phases 1–5 as defined in the master spec §5 (maps to roadmap Months 1–5). Each phase ends deployed, with its ADRs written during (not after) the phase.

## 8. Open questions
- Free quote API final choice (yfinance-class vs exchange-adjacent free tiers) — decide in Phase 1.
- Reranker: API-based first; local cross-encoder upgrade in Phase 4?
- Frontend: React+TS vs HTMX — decide by Phase 1 end (bias: thinnest thing that demos well).
