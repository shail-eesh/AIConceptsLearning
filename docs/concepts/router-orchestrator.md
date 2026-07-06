# Concept: Router / orchestrator (route by data shape) & the true agent loop

## What it is
The orchestrator (F6) classifies each query and dispatches it to the **cheapest capable
path** — Tier-1 tools / Tier-2 KB / Tier-3 RAG / MCP news / a multi-step agent / chat — using
a small model for the routing decision (model tiering). And it hosts the **one true agentic
loop** for genuinely multi-step questions.

## Where implemented
- Router: `agents/orchestrator/router.py` (`Route`, `classify_route`) + `prompts/router/v1.md`.
- True agent loop: `agents/orchestrator/research.py` (`ResearchAgent`) + `prompts/research_agent/v1.md`.
- Tests: `tests/agents/test_orchestrator.py`, `tests/agents/test_research_agent.py`.
- Grep markers: `# CONCEPT: routing`, `# CONCEPT: planning agent`.

## How it works here
`classify_route` runs a **small** model that returns a `Route` (structured output), failing
safe to `chat`. The orchestrator then calls the matching tier — the executable form of
ADR-002's "route by data shape, never RAG-everything": exact facts → Tier-2 (ms lookup),
discussion → Tier-3 RAG, numbers → Tier-1 tools, news → MCP. Because ~70% of queries are
simple, running the router (and those simple paths) on the small model is where model tiering
saves ~10× cost/latency (ADR-003).

The **research loop** is the one place the path genuinely varies, so it's a real LLM-directed
loop — running the FULL ADR-008 runtime (state machine, four budgets, failure taxonomy, stall
detection, context compaction). The project deliberately contains **both** a true agent (here)
and workflows (news-watcher) so it demonstrates building an agent loop *and* the judgment to
know when a workflow is better.

## Why this design
ADR-002 (right tool per data shape) + ADR-003 (model tiering) + ADR-008 (bounded true agent).
Routing makes the "cheapest capable path" real and measurable (routing accuracy is an eval
target ≥90%); the reasoning-trace panel surfaces the chosen route/tools/cost so a demo can
*show* the judgment, not just claim it.

## Pros / Cons
- **Pros:** cheapest path per query (big cost/latency win); explainable (route is visible);
  routing accuracy is measurable and gate-able; true agent reserved for where it's needed.
- **Cons:** a misroute sends a query down the wrong tier (mitigated by fail-safe to chat + a
  routing eval set); an extra LLM hop for classification (cheap, small model); two code paths
  (router + agent) to maintain.

## Alternatives
- **Always run the full agent loop:** simplest to wire, but pays agent cost/latency for
  trivial queries and adds failure surface. Rejected — routing is the cost story.
- **Keyword/regex router:** cheap and deterministic, but brittle on phrasing; the small-model
  classifier generalizes and fails safe. *When:* a few unambiguous intents.
- **Embedding-similarity routing (nearest labeled example):** no LLM call, fast; a fine
  alternative, and a documented optimization if router latency/cost ever matters.

## Interview Q&A
- **Q:** How do you avoid "RAG everything"? **A:** A router classifies intent and sends exact
  facts to a Tier-2 keyed lookup, discussion to RAG, numbers to tools — the cheapest capable
  path (ADR-002). Routing accuracy is an eval target.
- **Q:** Why run routing on a small model? **A:** Classification is high-volume, low-stakes —
  model tiering (ADR-003) makes the cheap model right; the large model is reserved for
  synthesis. ~70% of queries never touch it.
- **Q:** When do you use a true agent vs a workflow? **A:** A true agent only when the path
  genuinely varies (the multi-step research query); fixed pipelines (news-watcher) are
  workflows. Building both shows I know when *not* to use an agent.
- **Q:** What if the router misclassifies? **A:** It fails safe to chat, and a routing golden
  set gates accuracy in CI so regressions are caught.
