# Concept: Guardrails, semantic cache & latency SLOs (hardening)

## What it is
Three hardening concerns (F8):
- **Guardrails** — refuse regulated content (investment advice) and sanitize output (XSS).
- **Semantic cache** — serve near-duplicate queries from a recent-answer cache (latency + cost).
- **Latency SLOs** — measure per-route P50/P95 against ADR-003's budget and flag breaches.

## Where implemented
- Guardrails: `domain/guardrails.py` (`is_advice_request`, `ADVICE_REFUSAL`, `sanitize_output`)
  — the pure decision; `agents/guardrail_gate.py` (`advice_guardrail_hit`) — applies it at an
  entry point and records a `guardrail.check` OTel span. Wired into `agents/chat/engine.py`
  (`ChatEngine.run_events`, serving `/chat/stream`, the voice UI and the golden evals) and
  `agents/rag/service.py` (`RagService.answer`, serving `/v1/ask`). `sanitize_output` runs on
  every model final text in the engine and in `agents/rag/synthesize.py`.
- Semantic cache: `adapters/cache/semantic.py` (`InMemorySemanticCache`, epoch + TTL).
- SLOs: `adapters/observability/slo.py` (`LatencyTracker`, `SLOTarget`, `percentile`).
- Tests: `tests/agents/test_orchestrator.py` (pure functions),
  `tests/agents/test_guardrail_gate.py` (entry points: refusal with **zero** LLM calls, span
  attributes, output sanitization, `/chat/stream` + `/v1/ask`), `tests/test_eval_runner.py`
  (golden `refuses: true` cases pass with an empty fake LLM), `tests/adapters/test_slo.py`.
- Grep markers: `# CONCEPT: guardrails`, `semantic caching`, `latency engineering & SLOs`.

## How it works here
**Guardrails:** a deterministic `is_advice_request` short-circuits obvious advice questions
with a fixed refusal *before* the LLM runs — defense in depth over the prompt's own refusal
(cheaper, and not dependent on the model behaving). `sanitize_output` strips HTML as an
output-handling safeguard (the UI already renders via `textContent`).

*Where the gate sits matters.* It lives inside the shared pipelines (`ChatEngine`,
`RagService`), not in each FastAPI route, so every caller — the SSE chat route, voice (which
posts the transcript to the same `/chat/stream`), `/v1/ask`, and the eval runner — gets it
for free and nobody can add a route that forgets it. Order of checks per surface:

| Surface | Gate runs before | On hit |
|---|---|---|
| Chat (`ChatEngine.run_events`) | the first `llm.complete` | `final` event, `text=ADVICE_REFUSAL`, `stopped_reason="guardrail"`, `cost_usd="0"` |
| Ask (`RagService.answer`) | embedding, hybrid search, synthesis | `RagAnswer(answer=ADVICE_REFUSAL, refused=True, citations=[])` |

Only the **latest user turn** is checked: an earlier advice question in memory must not block
a later factual one. The decision is traced: a `guardrail.check` span carries
`guardrail.name="advice_refusal"`, `guardrail.surface` (`chat` | `ask`) and `guardrail.hit`,
so a trace explains "why did this request make no LLM call and cost $0", and hit rate per
surface is a dashboard query. The span is recorded on a pass as well, because a guardrail that
never logs its passes can't tell you its hit *rate*.

**Semantic cache:** embed the query, cosine-match against recent entries; above a threshold,
serve the cached answer. Staleness is managed by an **epoch** (bump when underlying data
changes → old entries invalid) and a **TTL** (news answers expire fast). Policy encoded in the
key/epoch: portfolio-specific answers are never served across users; volatile data has a short
TTL.

**SLOs:** `LatencyTracker` records per-route latencies and computes P50/P95; `breaches()`
compares them to `SLOTarget`s from ADR-003's budget (P50 < 2.5s, P95 < 6s; Tier-1 P99 < 1.5s).
"Every number is measured, not claimed" — these feed the public quality dashboard.

## Why this design
ADR-004 (advice refusal + output handling are showcased security dimensions), ADR-003
(semantic cache + latency budget as first-class tactics). Deterministic guardrails and a
cache-with-staleness-policy are the difference between a demo and a system you'd trust.

## Pros / Cons
- **Pros:** advice refusal guaranteed regardless of model; cache gives ~100ms repeats (great
  for demos) with correctness via epoch/TTL; SLOs make latency claims measurable/gate-able.
- **Cons:** heuristic advice detection can miss creative phrasing (the prompt refusal backs it
  up; adversarial evals in the golden set catch more); a semantic cache can serve a stale
  answer if epoch/TTL are misconfigured; percentiles need enough samples to be meaningful.

## Alternatives
- **LLM-only guardrail (rely on the prompt):** simpler, but a jailbreak or model slip bypasses
  it; a deterministic pre-check is defense in depth. Use both.
- **Exact-match cache only:** trivial, but misses paraphrases ("my P&L?" vs "what's my profit
  and loss?"); semantic matching catches those. *When:* keys are truly identical.
- **No cache:** simplest, but re-runs the full pipeline for repeats — wasteful on cost/latency.
- **A dedicated guardrails framework (e.g. NeMo Guardrails):** more features; heavier. Our
  focused checks are transparent and testable — the interview-relevant part.

## Interview Q&A
- **Q:** How do you guarantee the assistant refuses advice? **A:** A deterministic
  `is_advice_request` check short-circuits with a fixed refusal before the LLM even runs —
  defense in depth over the prompt, so it doesn't depend on the model behaving.
- **Q:** How does the semantic cache avoid serving stale answers? **A:** Entries are keyed by a
  data-version epoch (bumped when data changes) and carry a TTL (short for news); portfolio
  answers aren't shared across users. A near-duplicate hit above the cosine threshold is served
  only if it's the current epoch and unexpired.
- **Q:** How do you know your latency claims are true? **A:** A `LatencyTracker` records
  per-route P50/P95 and flags breaches against ADR-003's budget; the numbers go on a public
  dashboard — measured, not claimed.
- **Q:** Where do you enforce it — middleware, route, or pipeline? **A:** In the pipeline
  (`ChatEngine` / `RagService`), the narrowest place every entry point passes through. Route-
  level checks get forgotten when someone adds a route; HTTP middleware can't see the parsed
  conversation. Tests prove it: the fake LLM has an empty script and `llm.calls == []`.
- **Q:** How do you observe a guardrail? **A:** A `guardrail.check` OTel span with name,
  surface and hit flag, on passes too, so you get a hit *rate*, not just a list of hits.
- **Q:** Isn't a regex advice-detector easy to bypass? **A:** On its own, yes — that's why it's
  *defense in depth* alongside the prompt refusal, and adversarial cases live in the golden set
  so regressions are caught in CI.
