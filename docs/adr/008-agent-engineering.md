# ADR-008: Agent engineering standards

**Status:** Accepted · 2026-07-06 · Ref: https://www.anthropic.com/research/building-effective-agents

**Guiding principle:** simplest pattern that works — workflow (fixed steps) where the path is known; true agent (LLM-directed loop) only where the path genuinely varies. Each agent documents which it is and why. News-watcher & corporate-actions watcher = workflows; the multi-step research query = the one true agent loop.

## Standards
1. **State machine runtime:** every run persisted (`PLANNING → ACTING → OBSERVING → done/failed/escalated`), transitions as Kafka events → resumable, replayable, auditable.
2. **Bounded loops — four independent budgets:** max iterations (~8), max tokens/cost, wall-clock timeout, progress/stall detection (repeated identical tool+args or observations). Exhaustion ⇒ partial results **with explanation**, never silent failure.
3. **Tool-failure taxonomy:**
   - Transient (timeout, 429): backoff+jitter retries (max 3), per-dependency circuit breakers.
   - Permanent (404, bad ticker): no retry — error fed to the LLM as an observation to re-plan.
   - Model-output (invalid JSON/schema): bounded repair loop (max 2), then fallback.
   - Guardrail violations: refuse gracefully, log, no retry.
   - Budget/system: degrade per ADR-006, notify.
   Core idea: separate errors the **LLM should reason about** from errors the **runtime must handle**.
4. **Idempotency & safe side-effects:** idempotency key (run_id+step) on every action; consumers dedupe; LLM decisions never mutate state without deterministic validation; high-impact actions require human-in-the-loop (demoed via mock order tool).
5. **Context-window management:** compact history at ~50% of window (summarize old observations, pin critical facts); tools return relevant fields only (top-10 + count, not 200 headlines).
6. **Deterministic-first:** date math, dedupe, filtering, sorting = code; LLM = judgment only (materiality, intent, synthesis).
7. **Testing:** mocked-tool unit tests → **trajectory evals** (recorded scenarios asserting acceptable *paths*: API down, ambiguous ticker, stalled loop) → chaos drills in staging. Results on public dashboard.
8. **Full-fidelity observability:** one OTel trace + one Langfuse session per run; loop-termination reason always logged; "replay this run" debug view in admin UI.

## Consequences
(+) Production-credible agents; strongest interview differentiator in the project. (−) Meaningfully more code than a while-loop — that is the point.
