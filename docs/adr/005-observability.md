# ADR-005: Observability

**Status:** Accepted · 2026-07-06

## Decision
- **OpenTelemetry three signals** (traces, metrics, logs); trace context propagated FastAPI → Kafka headers → .NET service (cross-language distributed tracing is a deliberate showcase).
- **Langfuse** for LLM-native telemetry: every generation logged with prompt version, model, tokens, cost, latency, route; linked to OTel trace ID.
- **Golden metrics per route:** answer accuracy, citation validity %, cost/query, TTFT, P95, cache hit rate, agent alert precision, loop-termination reasons.
- **SLOs + alerting** in Grafana; quality/cost dashboards are **public** on the demo site.

## Why
LLM quality regressions are silent — observability *is* the safety net. Public dashboards turn claims into measurements.

## Consequences
(+) Debuggable agents, credible metrics. (−) ~10% of build time on instrumentation — accepted deliberately.
