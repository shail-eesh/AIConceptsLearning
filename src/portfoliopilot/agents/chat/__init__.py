"""Chat orchestration — the bounded tool-calling loop (F2).

The engine drives the classic tool-use loop (model -> tool calls -> observations ->
model -> ... -> final answer) with two ADR-008 guardrails baked in from day one: the loop
is **bounded** (never a `while True`), and tool errors are fed **back to the model as
observations** to repair, rather than crashing the request.
"""
