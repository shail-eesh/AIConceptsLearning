"""OpenTelemetry tracing setup.

CONCEPT: OpenTelemetry tracing (see docs/concepts/observability-otel.md)

OTel is the vendor-neutral standard for the three observability signals (traces, metrics,
logs). Here we wire **traces**: one `TracerProvider` per process, auto-instrumentation for
FastAPI (a span per HTTP request) and SQLAlchemy (a span per query), and a manual span
around each LLM call. All spans in a request share one trace id, so you can see
"request → DB query → LLM call" as a single timeline in Jaeger/Grafana Tempo.

WHY export is optional: if no OTLP endpoint is configured we install a provider with **no
exporter**, so instrumentation still runs (and tests can attach an in-memory exporter) but
nothing is shipped anywhere. The app behaves identically with or without a collector — you
opt into export by setting `OTEL_EXPORTER_OTLP_ENDPOINT`. (ADR-005 accepts ~10% build time
on instrumentation deliberately: in LLM systems, quality regressions are silent, so
observability *is* the safety net.)
"""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from sqlalchemy.ext.asyncio import AsyncEngine

from portfoliopilot.config import get_settings

_TRACER_NAME = "portfoliopilot"
_configured = False


def configure_tracing() -> None:
    """Install the global TracerProvider once (idempotent)."""
    global _configured
    if _configured:
        return
    settings = get_settings()
    resource = Resource.create({"service.name": settings.otel_service_name})
    provider = TracerProvider(resource=resource)
    # Only attach an exporter if an endpoint is configured; otherwise spans are created
    # but dropped (no-op) — keeps local/test runs dependency-free.
    if settings.otel_exporter_otlp_endpoint:
        exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint)
        provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _configured = True


def get_tracer() -> trace.Tracer:
    return trace.get_tracer(_TRACER_NAME)


def instrument_fastapi(app: object) -> None:
    """Add a span to every HTTP request handled by this app."""
    configure_tracing()
    FastAPIInstrumentor.instrument_app(app)  # type: ignore[arg-type]


def instrument_sqlalchemy(engine: AsyncEngine) -> None:
    """Add a span to every SQL statement. Uses the async engine's underlying sync engine."""
    configure_tracing()
    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)
