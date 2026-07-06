# Concept: Deterministic-first design + property-based testing

## What it is
Two intertwined ideas:

1. **Deterministic-first design** — anything that *can* be plain code *is* plain code.
   P&L, sorting, dedup, date math live in deterministic functions; the LLM is reserved
   for judgment (intent, materiality, synthesis). This is hard rule #1: **the LLM never
   computes numbers.**
2. **Property-based testing** — instead of only checking hand-picked examples, you state
   *invariants* that must hold for **any** valid input, and a tool (hypothesis) generates
   hundreds of cases trying to falsify them (and shrinks any failure to a minimal case).

## Where implemented
- `src/portfoliopilot/domain/pnl.py` — `compute_position_pnl`, `compute_portfolio_pnl`,
  `sort_by_performance`. Pure functions: domain models in, domain models out, no I/O.
- `tests/domain/test_pnl.py` — example tests + `@given` property tests.
- Grep marker: `# CONCEPT: deterministic-first`.

## How it works here
The math is trivial by design — `market_value - cost_basis` — but the *discipline* is the
point: this is the only place P&L is ever produced, and it's exact `Decimal` arithmetic
with no model in the loop. When the chat assistant answers "what's my P&L?", the LLM's
job is only to recognize the intent and call `compute_pnl`; the number comes from here.

Two deliberate choices: **exact values, rounding at the edge** (monetary results stay
unrounded so `unrealized_pnl == market_value - cost_basis` is exact — presentation rounds
to paise), and **skip unpriced holdings** rather than fabricate a price.

The property tests encode the invariants a finance system must never violate:
- `unrealized_pnl == market_value - cost_basis` (exactly, for any qty/price);
- `market_value == quantity × price`;
- sign of P&L tracks price direction;
- portfolio total == sum of positions == total_mv − total_cb.
hypothesis throws hundreds of Decimal combinations at these and shrinks any counter-
example to the smallest failing input — catching edge cases (tiny quantities, huge
prices, rounding boundaries) that hand-written examples miss.

## Why this design
ADR-002 / ADR-008 §6. LLMs are probabilistic text generators; asking one to do
arithmetic invites confident, wrong numbers (and is slower and costlier). Moving all
computation into tested, deterministic code makes answers correct, auditable, cheap, and
fast — and draws the interview-defensible line between "AI" and "engineering". It also
makes the system's numeric core testable *without any LLM or network at all*.

## Pros / Cons
- **Pros:** correct and reproducible numbers; no hallucinated math; fast and free
  (no tokens); property tests give broad coverage from a few invariants; the numeric
  core is unit-testable in isolation.
- **Cons:** more upfront design than "just ask the model"; property tests need
  well-chosen strategies and bounded ranges (bad strategies flake or miss); invariants
  must be stated carefully (a wrong invariant tests nothing).

## Alternatives
- **Let the LLM compute or "double-check" the math:** simplest to wire, but
  non-deterministic and unauditable — rejected outright for money (hard rule #1).
- **LLM writes code that is then executed (code-interpreter/tool-former):** powerful for
  open-ended analysis, but for fixed operations like P&L, pre-written tested functions
  are strictly safer. *When:* genuinely novel, user-specified computations.
- **Example-based tests only:** necessary and readable, but they cover the cases you
  thought of. Property tests cover the ones you didn't. We keep both.

## Interview Q&A
- **Q:** How do you stop the assistant from hallucinating P&L? **A:** It never computes
  it. The LLM only detects intent and calls a deterministic tool; every number comes from
  tested `Decimal` functions in `domain/pnl.py`.
- **Q:** What's property-based testing and why use it here? **A:** You assert invariants
  (e.g. `pnl == market_value − cost_basis`) and hypothesis generates hundreds of inputs
  to break them, shrinking failures to a minimal case. For financial math it gives
  confidence no hand-written example set can.
- **Q:** Why keep monetary values unrounded in the domain? **A:** So aggregate identities
  hold exactly and rounding can't compound; formatting to paise is a presentation concern
  done once at the edge.
- **Q:** Why skip unpriced holdings instead of erroring? **A:** A single missing delayed
  quote shouldn't fail the whole portfolio view, and fabricating a price would corrupt
  totals; the caller surfaces "unpriced" separately.
