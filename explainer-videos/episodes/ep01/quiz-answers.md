# EP01 · The Big Picture — quiz answers

The three questions asked at the end of the episode, with full answers and where to
look in the code.

---

## 1. Why is P&L calculated with `Decimal`, not `float`?

**Short answer:** a `float` cannot store most decimal amounts exactly, and money must be exact.

**Full answer**
- A `float` is binary floating point (IEEE 754). Values like `0.1` or `2890.50 × 0.07`
  have no exact binary form, so they are stored as the nearest approximation:
  `0.1 + 0.2 == 0.30000000000000004`.
- Those tiny errors **accumulate** across many positions and operations, and they show
  up as paise that don't reconcile. That is unacceptable in anything financial,
  and it's why banking systems never store money as floats.
- `Decimal` does base-10 arithmetic, so `Decimal("0.1") + Decimal("0.2") == Decimal("0.3")` exactly.
- In PortfolioPilot this matters for a concrete reason: the invariant
  `unrealized_pnl == market_value − cost_basis` must hold **exactly**, and the
  property-based tests (hypothesis) check it against thousands of random portfolios.
  With floats those tests would fail intermittently.
- Rounding is treated as a *presentation* concern: monetary values stay unrounded; only the
  percentage is rounded (to 2 dp, `ROUND_HALF_UP`). Formatting to paise happens at the edge.

**Interview angle:** "Where do you round?" Round as late as possible, and only for display.
Rounding in the middle of a calculation compounds errors and breaks invariants.

**In the code:** `src/portfoliopilot/domain/pnl.py`, `tests/domain/test_pnl.py`,
concept doc `docs/concepts/deterministic-pnl.md`.

---

## 2. Why does the router fall back to CHAT, not RAG, when it can't parse the model's output?

**Short answer:** when you're unsure, you fail toward the cheapest, safest option. A
parse failure means the router is unsure.

**Full answer**
- **Cost and latency:** CHAT is a single model call. RAG means a hybrid search, a rerank and
  a large-model synthesis, so it's slower and more expensive. Guessing the expensive route
  when we *don't know* the intent wastes money on the very queries we understand least.
- **Correctness risk:** RAG always returns *some* chunks. For a question that isn't really
  about documents, the model may write a confident answer grounded in irrelevant text.
  That's worse than a plain conversational reply.
- **Route by data shape (ADR-002):** sending an unknown question into retrieval by default
  would quietly bring back the "RAG everything" anti-pattern the project rejects.
- **Never crash:** the router catches `JSONDecodeError`, `KeyError` and `ValueError`
  (an unknown route name) and still returns a valid `Route`. Bad model output is a
  *model-output error* in the ADR-008 failure taxonomy. It is handled, not raised to the user.
- The CHAT path still runs behind guardrails, so a safe default stays safe.

**Interview angle:** this is the *fail-safe default* principle. Choose the fallback whose
worst case is cheapest and least harmful, not the one that is "most capable".

**In the code:** `src/portfoliopilot/agents/orchestrator/router.py` (`_FALLBACK = Route.CHAT`),
concept doc `docs/concepts/router-orchestrator.md`, ADR `docs/adr/002-three-tier-retrieval.md`.

---

## 3. Name the four budgets that bound every agent run.

| Budget | Default | Trips when |
|---|---|---|
| **Max iterations** | 8 | the loop has taken 8 turns |
| **Max cost** | $0.50 | cumulative token spend reaches the ceiling |
| **Wall-clock timeout** | 30 s | real elapsed time exceeds the limit |
| **Stall detection** | window of 3 | the last 3 steps have the identical signature (same tool + args, or same observation), so no new information is coming in |

**How it behaves**
- They are **independent**, and the **first one to trip ends the run**.
- On exhaustion the agent returns **partial results with an explanation**. It never hangs silently.
- The clock is **injected** (`clock: Callable[[], float] = time.monotonic`), so tests can
  simulate a timeout instantly without sleeping for 30 seconds.

**Why four and not one:** each one catches a different failure. A cheap model can loop for
a long time while spending little money (iterations and stall catch it). One expensive call
can blow the cost cap in a single step (cost catches it). A slow tool can hang with no
iterations at all (wall clock catches it).

**In the code:** `src/portfoliopilot/agents/runtime/budgets.py`, concept doc
`docs/concepts/agent-runtime-adr008.md`, ADR `docs/adr/008-agent-engineering.md` §2.
