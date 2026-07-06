# Concept: Observability with OpenTelemetry (+ LLM-native telemetry)

## What it is
Making the system's behavior visible. **OpenTelemetry (OTel)** is the vendor-neutral
standard for the three observability signals — traces, metrics, logs. We wire **traces**:
every HTTP request, DB query, and LLM call becomes a *span*, and all spans in one request
share a *trace id*, so you can see the whole "request → SQL → LLM" timeline as one waterfall
in Jaeger/Grafana Tempo. On top of generic traces sits **LLM-native telemetry** (Langfuse):
per-generation model, tokens, cost, and prompt version.

## Where implemented
- Setup: `src/portfoliopilot/adapters/observability/tracing.py` (`configure_tracing`,
  `instrument_fastapi`, `instrument_sqlalchemy`).
- LLM span decorator: `src/portfoliopilot/adapters/observability/llm_tracing.py`
  (`TracingLLMProvider`).
- Wiring: `api/app.py` (instrument FastAPI + SQLAlchemy), `api/dependencies.py`
  (`LoggingLLMProvider(TracingLLMProvider(LiteLLMProvider()))`).
- Collector (opt-in): `docker-compose.yml` `jaeger` service under the `obs` profile.
- Tests: `tests/adapters/test_observability.py` (in-memory span exporter).
- Grep marker: `# CONCEPT: observability-otel`.

## How it works here
`configure_tracing()` installs one `TracerProvider` (tagged `service.name`) per process.
Auto-instrumentation adds a span to every FastAPI request and every SQLAlchemy statement;
`TracingLLMProvider` adds a manual `llm.complete` span carrying model, token counts, USD
cost, and finish reason. Because it's a **decorator over the `LLMProvider` port**, it stacks
with the cost logger with zero call-site changes: `logging → tracing → LiteLLM`.

Export is **opt-in**: with no `OTEL_EXPORTER_OTLP_ENDPOINT`, the provider has no exporter —
spans are created (so instrumentation and tests work) but shipped nowhere, and the app runs
identically. Set the endpoint (and `docker compose --profile obs up` for Jaeger) to see
traces in a UI. The `llm.complete` span is also the exact hook for a **Langfuse** generation
(model/tokens/cost/prompt-version linked to the trace id) — a documented drop-in that needs
no account to run.

## Why this design
ADR-005: in LLM systems, quality/cost regressions are *silent* — a prompt tweak can quietly
tank accuracy or 5× cost with no error. Tracing + LLM telemetry is the safety net. OTel
because it's the enterprise standard and vendor-neutral (swap Jaeger→Tempo→Datadog without
code change); Langfuse because it captures the LLM-specific dimensions OTel doesn't (prompt
version, cost per generation). ADR-005 accepts ~10% of build time on instrumentation
deliberately.

## Pros / Cons
- **Pros:** one trace shows request→DB→LLM end to end; cost/tokens visible per call; export
  backend swappable; opt-in export keeps local/CI runs dependency-free; decorator adds
  spans with no call-site churn.
- **Cons:** instrumentation has a runtime + build-time cost; another moving part (collector)
  in prod; span attributes can leak sensitive data if you're careless (we log usage/metadata,
  not prompt contents); OTel's "provider set once" rule complicates test setup (handled by
  attaching an in-memory exporter to the existing provider).

## Alternatives
- **Plain logging only:** simplest, but you lose the causal timeline across components and
  per-request correlation. We keep structured logs *and* traces.
- **Vendor-specific APM (Datadog/New Relic agent):** great UX, but proprietary and pricey;
  OTel exports to them too, so instrument once with OTel and choose the backend later.
- **Langfuse alone (no OTel):** captures LLM calls beautifully but not DB/HTTP spans; the two
  are complementary — OTel for the system trace, Langfuse for the LLM layer, linked by trace id.

## Interview Q&A
- **Q:** Why OpenTelemetry rather than a vendor agent? **A:** Vendor-neutral standard —
  instrument once, export to Jaeger/Tempo/Datadog/etc. without code changes. Avoids lock-in
  and is the enterprise default.
- **Q:** How do you see an LLM call inside a request trace? **A:** A `TracingLLMProvider`
  decorator emits an `llm.complete` span (model, tokens, cost) within the request's trace, so
  the LLM call appears in the same waterfall as the HTTP handler and DB queries.
- **Q:** Why is tracing extra-important for LLM apps? **A:** Failures are silent — no
  exception when a prompt change halves accuracy or doubles cost. Traces + per-generation
  telemetry (Langfuse) make those regressions observable, which is the point of ADR-005.
- **Q:** Does it run without a collector? **A:** Yes — export is opt-in via an env var; with
  none set, spans are created but dropped, so dev/CI need no infrastructure.
