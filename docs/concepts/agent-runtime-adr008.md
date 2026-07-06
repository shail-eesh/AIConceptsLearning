# Concept: The agent runtime (ADR-008) — state machine, budgets, taxonomy, idempotency

## What it is
The production-credible way to build agents: not a `while True` with `try/except`, but a
**persisted state machine** with **four independent budgets**, a **tool-failure taxonomy**,
and **idempotent side-effects**. This is the project's strongest interview differentiator.

## Where implemented
- `agents/runtime/machine.py` — `AgentRun` state machine (PLANNING→ACTING→OBSERVING→
  done/failed/escalated), validated transitions, emit hook.
- `agents/runtime/budgets.py` — `Budgets` + `BudgetTracker` (iterations, cost, wall-clock, stall).
- `agents/runtime/errors.py` — `FailureClass` + per-class `RetryPolicy`.
- `agents/runtime/idempotency.py` — keys + dedupe guard.
- Tests: `tests/agents/test_agent_runtime.py`.
- Grep markers: `# CONCEPT: agent-as-state-machine`, `bounded autonomy`, `tool-failure taxonomy`.

## How it works here
**State machine (§1):** every run is explicit states with recorded transitions; each
transition can be emitted (to Kafka `agent.runs.events`) so runs are resumable (checkpoint =
last state), replayable, and auditable. Illegal transitions raise immediately.

**Four budgets (§2):** `BudgetTracker.check()` returns the first tripped budget — max
iterations, max USD cost, wall-clock timeout, or **stall** (the last N step signatures
identical = "no new information"). The clock is injected, so all four are unit-tested
deterministically. On exhaustion the agent returns partial results *with an explanation*.

**Failure taxonomy (§3):** every tool error is classified — transient (retry w/ backoff),
permanent (feed to the LLM as an observation, no retry), model-output (bounded repair),
guardrail (refuse), budget (degrade). The core idea: separate errors the **LLM should reason
about** from errors the **runtime must handle** — most tutorial agents blanket-catch and get
this wrong.

**Idempotency (§4):** every action carries a `run_id+step` key; a dedupe guard makes retries
and Kafka replays no-ops — which is what makes the event-driven pipelines safe to re-run.

## Why this design
ADR-008. An unbounded while-loop with try/except is exactly what fails silently in
production (burns budget, hangs, double-acts). The extra code — a state machine, four
budgets, a taxonomy — *is* the reliability. The Phase-1 chat loop previewed it; the
news-watcher and the Phase-4 true agentic loop run on it.

## Pros / Cons
- **Pros:** can't hang or run away (four budgets); resumable + replayable + auditable;
  failures handled by class, not blanket-caught; safe side-effects via idempotency;
  every part unit-testable (injected clock, in-memory guard).
- **Cons:** meaningfully more code than a while-loop (the deliberate point); persisting state
  + emitting events is infra to run; taxonomy/budgets need tuning per agent.

## Alternatives
- **Unbounded while-loop + try/except:** the tutorial default — hangs, over-spends, and
  hides failures. Rejected; it's the anti-pattern ADR-008 exists to replace.
- **A framework's agent executor (LangChain/AutoGen/CrewAI):** faster to start, but the
  bounds/failure policy/observability become someone else's defaults; here they're explicit
  and auditable — the interview-relevant part. *When:* prototyping or standard flows.
- **Durable-execution engines (Temporal, Durable Functions):** excellent for resumable
  workflows at scale; heavier to run. Our state machine + Kafka is the lightweight analogue,
  and Temporal is the documented scale-up.

## Interview Q&A
- **Q:** Why are your agents state machines, not while-loops? **A:** Resumability,
  replayability, and audit. A while-loop can't checkpoint or be replayed for debugging, and
  it fails silently. Each transition is an event, so I can replay any run.
- **Q:** What are the four budgets and why four? **A:** Iterations, cost, wall-clock, and
  stall detection — different failure modes (loops, spend, hangs, no-progress) need different
  ceilings; whichever trips first ends the run with a partial result + explanation.
- **Q:** What's the point of the failure taxonomy? **A:** To route each error correctly:
  some (bad ticker, invalid JSON) the LLM should *see and re-plan on*; others (timeouts, cost
  caps) the runtime must handle (retry/degrade). Blanket try/except conflates them.
- **Q:** How do retries not double-alert? **A:** Every action has a `run_id+step` idempotency
  key; consumers dedupe on it, so retries and Kafka replays are no-ops.
