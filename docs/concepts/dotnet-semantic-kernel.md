# Concept: Polyglot .NET/Semantic Kernel service & cross-language tracing

## What it is
A second service written in **.NET 8 + Semantic Kernel** (the corporate-actions watcher)
sharing the same Kafka topics as the Python services, with **OpenTelemetry trace context
propagated across the language boundary** so one trace spans Python → Kafka → .NET.

## Where implemented
- `dotnet/CorpActionsWatcher/` — `Program.cs` (OTel + host wiring),
  `CorporateActionsWorker.cs` (Kafka consumer, trace-context extraction, SK classification),
  `.csproj`, `dotnet/README.md`.
- Python side of the seam: the producer sets a `traceparent` Kafka header (Phase-3 wiring).
- Grep marker: `# CONCEPT: cross-language distributed tracing` (in the C# comments).

## How it works here
The worker consumes `documents.parsed`, and — the key part — **restores the W3C `traceparent`
from the Kafka message headers** to start its `Activity` as a child of the Python span, so
both are the same distributed trace. Both services export OTLP to the same collector, so
Jaeger/Tempo shows the full Python→Kafka→.NET timeline. **Semantic Kernel** (the .NET AI
standard) does the judgment step (classify/extract corporate actions), mirroring the Python
side's "LLM does judgment, deterministic code does the rest" discipline.

Status: a documented, well-commented scaffold. Kafka + OTel + SK are wired; the classification
prompt and alert producer are stubbed with TODOs. Building requires the .NET 8 SDK (not
installed in this environment), which is why it's scaffolded rather than run here.

## Why this design
ADR-001 (deliberate polyglot: prove 20-yr .NET depth transfers to AI; SK is the enterprise
.NET AI standard) + ADR-005 (cross-language distributed tracing is a deliberate showcase —
few candidates can demo one trace crossing a language boundary via Kafka headers).

## Pros / Cons
- **Pros:** demonstrates polyglot event-driven architecture and cross-language observability;
  reuses the shared Kafka schemas; SK gives .NET-native AI orchestration; one trace end to end.
- **Cons:** a second toolchain/runtime to build and operate; trace propagation must be wired
  on both sides (a header contract to keep in sync); scaffolded here (needs the .NET SDK to run).

## Alternatives
- **All-Python (no .NET service):** simpler ops, but forfeits the polyglot proof point and the
  cross-language-tracing showcase — both deliberate goals here.
- **Share state via a DB instead of Kafka:** loses replay/fan-out and the clean trace-header
  propagation seam. Kafka is the backbone (ADR-001).
- **LangChain-style Python agent for corporate actions:** works, but doesn't demonstrate the
  .NET/SK competency the project sets out to show.

## Interview Q&A
- **Q:** Why a .NET service in a Python project? **A:** A deliberate polyglot decision
  (ADR-001): it proves my .NET background transfers to AI, uses Semantic Kernel (the .NET AI
  standard), and lets me demonstrate cross-language distributed tracing.
- **Q:** How does one trace span Python and .NET? **A:** The Python producer writes the W3C
  `traceparent` into a Kafka header; the .NET consumer restores it and starts its span as a
  child. Both export OTLP to the same collector, so Jaeger shows Python→Kafka→.NET as one
  trace.
- **Q:** What does Semantic Kernel do here? **A:** The judgment step (classify/extract
  corporate actions) — the same "LLM for judgment, code for the rest" split as the Python
  side, just in the .NET AI-orchestration framework.
