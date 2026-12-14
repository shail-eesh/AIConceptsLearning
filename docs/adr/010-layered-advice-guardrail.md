# ADR-010: Layered advice guardrail with a decision model

**Status:** Accepted · 2026-12-15
**Supersedes in part:** the "regex is enough" stance in ADR-004's advice-refusal section.
**Plan / reasoning:** `docs/plans/advice-guardrail-and-open-items.md` (Part 1).

## Context

PortfolioPilot must never give investment advice (hard rule 10). Until now the only
deterministic check was a keyword list (`is_advice_request`). A live test showed what that
misses: "Can I long TCS now?" passed the guardrail and the agent answered it. On a golden set
of 20 advice paraphrases the keyword rules alone **missed 15 of 20** (0 false alarms).
Keyword lists are precise but can't cover how people actually ask ("is it wise to get into
HDFC Bank right now?").

## Decision

Three layers, cheapest first, all wired in `agents/orchestrator/turn.py`:

1. **Keyword rules** (`domain/guardrails.py`). Free, deterministic, high precision. A match
   blocks immediately and no model runs.
2. **Input classifier**, live mode only, behind a `TextClassifier` port
   (`domain/ports.py`). It runs **in parallel with the router** (`asyncio.create_task`), so
   it adds no latency on the normal path. It returns a probability; the decision is
   deterministic code: `should_block(result, check, threshold)` with
   `ADVICE_THRESHOLD=0.5`, tuned on the golden set.
3. **Output classifier** on any answer a model wrote. If the answer recommends a trade, it's
   replaced with the fixed refusal and isn't cached.

Adapters (`adapters/classifier/`), chosen by `ADVICE_CLASSIFIER`:

- `gemini_decisions` (default): Gemini Decisions (`gemini-decision-1`), a discriminative
  model that scores fixed options and returns calibrated probabilities. Billed on input
  only (about $0.10 per 1M tokens).
- `llm`: the small chat model with a versioned prompt (`prompts/advice_classifier/v1.md`)
  returning strict JSON. The fallback when no decision model is available.
- `none`: keyword rules only (also what offline mode does).

**Failure behaviour: fail open to the keyword rules.** If the classifier errors or times
out, the turn continues with layer 1's verdict, the trace logs it, and the output check still
runs. Failing closed would block every question during a provider outage. Layer 1 and the
system-prompt refusal still stand.

## Evidence (live, `uv run python -m evals.advice_guardrail`, 48 cases)

| Configuration | Missed advice (of 20) | False alarms (of 20) | p50 latency | Cost for the set |
|---|---|---|---|---|
| Keyword rules only | 15 | 0 | ~0 ms | $0 |
| Keywords + Gemini Decisions (default) | 0 | 0 | 366 ms (parallel) | $0.00075 |
| Keywords + LLM classifier (flash-lite) | 0 | 1 | 571 ms (parallel) | $0.00699 |

The LLM classifier's one false alarm was "Should I worry about the TCS news?". CI gates the
default configuration at ≤10% misses and ≤10% false alarms.

## Alternatives considered

- **Fold the guardrail into the router prompt** (one flash-lite call returns route + an
  `advice` flag). Rejected:
  1. the separate call is nearly free and runs in parallel;
  2. defence in depth needs independent layers, and one injection would have to fool only
     one prompt;
  3. routing prompts change often, and each change would silently move the compliance
     boundary;
  4. a probability with a tuned threshold beats a yes/no;
  5. a decision model can't route, so merging means giving up the better classifier;
  6. the trace shows the router's and the guardrail's verdicts separately.
  *When merging would be right:* very high traffic, low-stakes domain, or no decision model
  available.
- **LLM classifier as the default.** Works (0 misses), but about 9× the cost, slower, and
  one false alarm on the golden set. Kept as the fallback adapter.
- **Fine-tuned small classifier (e.g. a BERT-class model) self-hosted.** Best cost at scale,
  but needs labelled data, training and serving. Overkill for a learning project; revisit
  with real traffic.
- **Guardrail frameworks (NeMo Guardrails, Llama Guard).** General safety taxonomies don't
  cover "investment advice" well without customization; heavier than a port + two adapters.
- **Fail closed.** Safer on paper, but an outage would block every question. Rejected; the
  keyword layer and prompt refusal remain during outages.

## Consequences

- One extra small call per live question (about $0.00002) and no added latency on the
  normal path.
- Third-party model dependency, isolated behind `TextClassifier`. Swapping vendors is an
  adapter change, and the golden set re-qualifies it.
- New behaviour comes with evals (rule 9): `evals/golden/advice_guardrail.json`,
  `evals/advice_guardrail.py`, a CI step, and orchestrator tests for block, output
  replacement, fail-open, keyword short-circuit, and offline.
