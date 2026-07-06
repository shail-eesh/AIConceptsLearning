# Concept: The chat tool-calling loop (bounded, self-repairing)

## What it is
The orchestration that turns "user asks a question" into "model calls tools, reads the
results, and answers." It's the canonical **agentic tool-use loop** — model → tool calls →
observations → model → … → final answer — but with two production guardrails wired in from
the start: the loop is **bounded** (never `while True`) and tool errors are fed **back to
the model as observations** so it can self-repair instead of crashing.

## Where implemented
- `src/portfoliopilot/agents/chat/engine.py` — `ChatEngine.run()`, `ChatResult`,
  `ToolInvocation`.
- Tests: `tests/agents/test_chat_engine.py` (clean turn, arg-repair round, budget cutoff).
- Grep marker: `# CONCEPT: function-calling loop`.

## How it works here
`ChatEngine.run(messages, ctx)` copies the conversation, asks the registry for the allowed
tool schemas, and loops up to `max_iterations`:

1. Call the LLM with the conversation + tool schemas.
2. If the reply has **no tool calls**, it's the final answer → return it.
3. Otherwise, run each tool call through the registry, append each result as a `tool`
   message (an *observation*), and loop.

Every tool call is recorded as a `ToolInvocation` (name, args, result, error) — the trace
that feeds the reasoning panel (Step 10 / Phase 4) and makes the loop testable. Costs from
each model round accumulate into `ChatResult.total_cost_usd`.

**Bounded (ADR-008 §2):** the `for _ in range(max_iterations)` is the whole safety story —
if the model never stops calling tools, the loop ends and returns a *partial answer with an
explanation* (`stopped_reason="max_iterations"`), never a hang.

**Errors as observations (ADR-008 §3):** `_invoke_tool` catches `ToolArgsError` /
`ToolPermissionError` and returns the error **as the tool's JSON result**, so the model
sees "invalid arguments: …" and can re-issue a corrected call. These are errors the LLM
should reason about; unexpected exceptions still propagate to the runtime.

Because the engine depends only on the `LLMProvider` port and the registry, the tests drive
every path with a scripted `FakeLLMProvider` — deterministic, offline, no key.

## Why this design
This is a Phase-1 preview of the full agent runtime (ADR-008): even the "simple" chat loop
gets bounds and a failure policy, because an unbounded `while` with `try/except` is exactly
what fails silently in production. Keeping the engine port-only makes it fully unit-testable
and keeps memory/streaming/HTTP concerns out of the core loop.

## Pros / Cons
- **Pros:** can't hang or loop forever; recovers from bad tool args without crashing;
  fully deterministic tests; emits a trace for observability; provider-agnostic.
- **Cons:** returning partials on exhaustion can mask a prompt/tool bug (surfaced via the
  `stopped_reason` + trace); a single global iteration budget is coarse (Phase 3 adds the
  full four-budget model: iterations, cost, wall-clock, stall detection); non-recoverable
  tool errors still need handling upstream.

## Alternatives
- **Unbounded `while` until the model stops:** simplest, and the standard tutorial shape —
  and the classic way agents hang or burn budget. Rejected (ADR-008 §2).
- **Raise on tool errors:** easy, but throws away the model's ability to recover from its
  own bad arguments; feeding errors back is both more robust and more capable.
- **Let a framework own the loop (LangChain AgentExecutor, OpenAI Assistants):** less code,
  but the bounds/failure policy become someone else's defaults; here the loop is small,
  explicit, and auditable — the interview-relevant part.
- **Token-stream everything including tool rounds:** better perceived latency, more complex;
  we stream structured events at the SSE endpoint (Step 10) instead, which also surfaces the
  tool calls to the UI.

## Interview Q&A
- **Q:** How do you stop an agent loop from running forever? **A:** A hard
  `max_iterations` bound; on exhaustion it returns a partial answer with an explanation and
  a `stopped_reason`, never a hang. Phase 3 extends this to four budgets (iterations, cost,
  wall-clock, stall).
- **Q:** What happens when the model calls a tool with bad arguments? **A:** The registry
  raises `ToolArgsError`; the engine serializes it back as the tool's result so the model
  can repair on the next round — an error the LLM reasons about, not a crash.
- **Q:** How do you test this without hitting a real model? **A:** The engine depends on the
  `LLMProvider` port; a `FakeLLMProvider` scripts each round (tool calls then final text),
  so every path — clean turn, repair, budget cutoff — is deterministic and offline.
- **Q:** Where do the numbers in the answer come from? **A:** From the tools, which call the
  deterministic domain. The model orchestrates and phrases; it never computes (hard rule #1).
