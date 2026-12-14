# Concept: Guardrails, semantic cache & latency SLOs (hardening)

## What it is
Three hardening concerns (F8):
- **Guardrails** — refuse regulated content (investment advice) and sanitize output (XSS).
- **Semantic cache** — serve near-duplicate queries from a recent-answer cache (latency + cost).
- **Latency SLOs** — measure per-route P50/P95 against ADR-003's budget and flag breaches.

## Where implemented
- Guardrails: `domain/guardrails.py` (`is_advice_request`, `ADVICE_REFUSAL`, `sanitize_output`,
  `ClassifierCheck`, `should_block`); classifier port `domain/ports.py::TextClassifier`;
  adapters `adapters/classifier/gemini_decisions.py` and `llm_classifier.py`; wiring in
  `agents/orchestrator/turn.py`; eval `evals/advice_guardrail.py` (ADR-010).
- Semantic cache: `adapters/cache/semantic.py` (`InMemorySemanticCache`, epoch + TTL).
- SLOs: `adapters/observability/slo.py` (`LatencyTracker`, `SLOTarget`, `percentile`).
- Tests: `tests/agents/test_orchestrator.py`, `tests/adapters/test_slo.py`.
- Grep markers: `# CONCEPT: guardrails`, `semantic caching`, `latency engineering & SLOs`.

## How it works here
**Guardrails: three layers, cheapest first (ADR-010).**
1. *Keyword rules* (`is_advice_request`): free and precise. A match returns the fixed refusal
   before any model runs.
2. *Input classifier* (live mode): scores "is this asking for advice?" **in parallel with the
   router**, so it adds no latency. It returns a probability; plain code compares it with a
   threshold tuned on the golden set (`should_block`). The model scores, code decides.
3. *Output classifier*: checks what a model wrote. An answer that recommends a trade is
   replaced with the refusal and not cached. `sanitize_output` also strips HTML.

If the classifier fails, the turn **fails open** to layer 1 and logs it. Failing closed
would block every question during an outage.

**Decision model vs LLM judge.** The default classifier is Gemini Decisions, a
*discriminative* model: you give it fixed options and it returns calibrated probabilities.
No text is generated, so you pay for input tokens only. The fallback is a small chat model
asked for strict JSON (an "LLM judge"), which is flexible but costs more and gives a hard
yes/no. Measured on 48 golden cases:

| Configuration | Missed advice /20 | False alarms /20 | p50 | Cost |
|---|---|---|---|---|
| Keywords only | 15 | 0 | ~0 ms | $0 |
| Keywords + Gemini Decisions | 0 | 0 | 366 ms | $0.00075 |
| Keywords + LLM classifier | 0 | 1 | 571 ms | $0.00699 |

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
- **Cons:** keyword rules alone miss most paraphrases (15/20). The classifier layer closes
  that gap but adds a model dependency and about $0.00002 per question; a semantic cache can serve a stale
  answer if epoch/TTL are misconfigured; percentiles need enough samples to be meaningful.

## Alternatives
- **Guardrail inside the router prompt:** saves one call, but one injection then defeats
  routing and safety together, and every routing tweak moves the compliance boundary.
  Rejected (ADR-010).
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
- **Q:** Isn't a regex advice-detector easy to bypass? **A:** Yes. Measured, it missed 15/20
  paraphrases. So it's layer 1 of 3: a decision model scores every question in parallel with
  the router (0/20 missed, 0 false alarms) and an output check covers what the model writes.
  The golden set gates it in CI.
- **Q:** Why a decision model instead of asking an LLM "is this advice?" **A:** It returns
  calibrated probabilities over fixed options, so the threshold can be tuned. It bills input
  tokens only and never writes free text you have to parse. On our set it was about 9×
  cheaper than the LLM judge and had no false alarms.
- **Q:** What if the classifier is down? **A:** Fail open to the keyword rules and log it.
  Failing closed would turn a vendor outage into a full outage. The prompt refusal and the
  output check still apply.
