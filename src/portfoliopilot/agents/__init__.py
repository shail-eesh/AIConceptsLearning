"""Agents layer — bounded agent runtimes & background workers.

Populated from Phase 3 (ADR-008): the news-watcher workflow, the corporate-actions
watcher's Python side, and the one true agentic loop. Every runtime here is a
persisted state machine with four budgets (iterations, cost, wall-clock, stall)
and a tool-failure taxonomy. No unbounded while-loops — ever.

Kept as an empty package in Phase 1 so the architecture is visible from day one.
"""
