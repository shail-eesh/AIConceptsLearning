# Concept: Explainable AI pipeline (the teaching UI)

## What it is
An AI answer is the end of a pipeline: guardrails, a router, a cache, then one of several
retrieval or tool paths, then output checks. Users (and interviewers) usually see only the
final text. An explainable pipeline streams each stage as a structured event, so the UI can
draw *which systems ran, why, with what data, and what it cost*, while the answer is being
built.

## Where implemented
- `src/portfoliopilot/agents/orchestrator/turn.py`: `TurnOrchestrator`, one turn end to end.
- `src/portfoliopilot/agents/orchestrator/trace.py`: `TraceStep`, `Node`, `CONCEPTS`.
- `src/portfoliopilot/domain/intent.py`: the offline keyword router and fact-key parser.
- `src/portfoliopilot/agents/orchestrator/answers.py`: offline answer templates.
- `src/portfoliopilot/api/demo_scenarios.py`: guided scenarios (also the test oracle).
- `src/portfoliopilot/api/static/app.js`: flow diagram, step log, playback.
- `tests/agents/test_turn_orchestrator.py`: trajectory evals for every scenario.

## How it works here
1. `/chat/stream` (SSE) runs `TurnOrchestrator.run()`, an async generator.
2. Every stage creates a `TraceStep` (node, system touched, concept tags, plain-language
   log lines, optional data such as BM25/vector/fused rankings) and yields it twice:
   `running` when it starts, then `done`/`skipped`/`hit`/`blocked`/`error` when it ends.
3. The pipeline: input guardrail → router → semantic cache (RAG and fact answers only) →
   one path (tools · KB fact · RAG · MCP news · research agent · chat) → output guardrail
   → cache store → memory.
4. LLM calls go through `MeteredLLM`, a decorator that records model, tokens and cost
   per call, so the final event reports exactly what the turn spent.
5. The browser queues events and plays them back at a chosen speed (slow, normal,
   instant), lighting nodes in an SVG flow diagram and appending a log card per step.
   "Replay" re-plays the recorded events without calling the server again.
6. **Offline mode** (no API key): each LLM step is replaced by a labelled deterministic
   stand-in (keyword router, fixed tool plan, templates, extractive RAG). Every other system
   (Postgres, pgvector, BM25, the reranker, MCP, the cache) still runs for real.

## Why this design
- **Honest trace:** the steps are emitted by the code that does the work, not narrated
  afterwards, so the diagram can't claim a path the system didn't take. The trajectory
  tests replay every UI scenario and assert the route and steps (ADR-008 §7, rule 9).
- **Deterministic numbers:** offline templates only *format* tool output (Indian digit
  grouping); they never compute (rule 1, ADR-002).
- **Route by data shape** is visible: a date question goes to the keyed KB, and when no
  fact exists the trace shows the KB step skipped and RAG taking over (ADR-002).
- **Observability for users:** the same per-step timings, tokens and cost that go to
  OTel/Langfuse (ADR-005) are shown in the UI.

## Pros / Cons
- **Pros:** teaches by showing; debugging aid; doubles as a trajectory eval harness;
  works with no API key.
- **Cons:** the stage events are a second contract to maintain next to OTel spans;
  offline answers are visibly worse than LLM answers (intentionally labelled);
  the playback delay is artificial (it can be switched to "Instant").

## Alternatives
- **Only OTel/Jaeger/Langfuse:** the right tool for engineers, too heavy for a learner.
  We keep both; the UI trace is the friendly view.
- **LLM-written explanations of what it did:** cheap to build but unverifiable. The
  model can describe steps it never took. Rejected for exactly that reason.
- **LangGraph Studio-style graph UIs:** great when you already use LangGraph; our runtime
  is our own (ADR-008), so a small custom view fits better.

## Interview Q&A
- **Q:** How do you stop an "explain what happened" UI from lying? **A:** Emit events from
  the code path itself and test it: every advertised scenario is replayed in CI and must
  take the route it claims.
- **Q:** Why is the semantic cache skipped for P&L questions? **A:** Those answers are
  personal and change with prices. Only document-derived answers (RAG/facts) are cached,
  and an epoch bump invalidates them all at once when data changes.
- **Q:** How does the demo run without an API key? **A:** Ports and adapters: the LLM
  steps get deterministic stand-ins behind the same interfaces, and every non-LLM system
  still runs for real.
