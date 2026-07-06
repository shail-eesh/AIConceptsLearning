"""Agent runtime (ADR-008): bounded state machines with a tool-failure taxonomy.

The production-credible core of the project's agents. Every agent run is a persisted state
machine with FOUR independent budgets (iterations, cost, wall-clock, stall) and a typed
failure taxonomy that separates "errors the LLM should reason about" from "errors the runtime
must handle". This is what the Phase-1 chat loop previewed; here it's a reusable runtime the
news-watcher (F5) and the true agentic loop (Phase 4) build on.
"""
