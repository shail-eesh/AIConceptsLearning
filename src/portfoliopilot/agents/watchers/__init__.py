"""Background watcher agents (F5).

Workflow-pattern agents (ADR-008): fixed pipelines where the LLM only does judgment
(materiality classification), everything else is deterministic code. Bounded, idempotent,
and observable — the news-watcher lives here; the corporate-actions watcher is the .NET
service (`dotnet/`).
"""
