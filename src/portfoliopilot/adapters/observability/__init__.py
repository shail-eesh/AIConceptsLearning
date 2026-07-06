"""Observability adapters — OpenTelemetry tracing (+ Langfuse hook, ADR-005).

Sets up distributed tracing so every HTTP request, DB query, and LLM call becomes a span
in one trace. Exports to an OTLP collector when configured; otherwise a no-op so the app
runs identically with or without a collector.
"""
