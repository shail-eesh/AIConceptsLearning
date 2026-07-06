"""Orchestrator (F6): route each query to the cheapest capable path, and the true agent loop.

The router classifies intent → Tier-1 tools / Tier-2 KB / Tier-3 RAG / MCP news / multi-step
research / chat. The one true agentic loop (research) lives here too, exercising the full
ADR-008 runtime — the deliberate "I can build an agent loop AND know when not to" showcase.
"""
