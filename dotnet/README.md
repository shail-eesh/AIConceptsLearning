# CorpActionsWatcher (.NET 8 + Semantic Kernel)

The polyglot service (ADR-001): a .NET 8 worker that watches corporate actions (AGMs,
dividends, ex-dates), feeds the Tier-2 knowledge base, and emits advance alerts — sharing
Kafka topics with the Python services and propagating OpenTelemetry trace context across the
language boundary.

## Why .NET here (the deliberate decision)
- Proves a 20-year .NET/enterprise background transfers directly to AI engineering.
- **Semantic Kernel** is the enterprise .NET AI-orchestration standard.
- Demonstrates **cross-language distributed tracing**: a run started in Python continues as
  one trace through Kafka into .NET (the W3C `traceparent` header is restored on consume).

## Build & run (needs the .NET 8 SDK)
```bash
dotnet run --project dotnet/CorpActionsWatcher
```
Environment: `KAFKA_BOOTSTRAP` (default `localhost:9092`),
`OTEL_EXPORTER_OTLP_ENDPOINT` (same collector the Python side uses).

> Status: documented scaffold. The Kafka wiring, Semantic Kernel classification, and OTel
> exporter are set up; the classification prompt + producer are stubbed with clear TODOs.
> It compiles against the referenced packages once the .NET 8 SDK is installed.

## How the trace crosses the boundary
1. Python produces to `documents.parsed` and sets a `traceparent` Kafka header from the
   current OTel span (W3C Trace Context).
2. This worker reads that header on consume and starts its `Activity` with the extracted
   parent context — so the .NET span is a child of the Python span, one trace end to end.
3. Both export OTLP to the same collector → the full Python→Kafka→.NET timeline in Jaeger.
