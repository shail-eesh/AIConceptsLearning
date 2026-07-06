"""Tests for OTel LLM tracing — assert a span is created with cost/token attributes.

Uses an in-memory span exporter (no collector needed), so this runs fully offline.
"""

from __future__ import annotations

from decimal import Decimal
from typing import cast

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.observability.llm_tracing import TracingLLMProvider
from portfoliopilot.adapters.observability.tracing import configure_tracing
from portfoliopilot.domain.llm import LLMResponse, Message, Role, Usage


def _install_memory_exporter() -> InMemorySpanExporter:
    # OTel only lets the global provider be set once; instead of replacing it, ensure our
    # SDK provider is installed and attach an in-memory exporter to it for assertions.
    configure_tracing()
    provider = cast(SDKTracerProvider, trace.get_tracer_provider())
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return exporter


async def test_llm_call_emits_span_with_usage_attributes() -> None:
    exporter = _install_memory_exporter()
    inner = FakeLLMProvider(
        [
            LLMResponse(
                message=Message(role=Role.ASSISTANT, content="hi"),
                model="gemini/gemini-2.5-flash",
                usage=Usage(input_tokens=42, output_tokens=7, cost_usd=Decimal("0.0005")),
                finish_reason="stop",
            )
        ]
    )
    provider = TracingLLMProvider(inner)

    await provider.complete([Message.user("hello")], model="gemini/gemini-2.5-flash")

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "llm.complete"
    assert span.attributes is not None
    assert span.attributes["llm.request.model"] == "gemini/gemini-2.5-flash"
    assert span.attributes["llm.usage.input_tokens"] == 42
    assert span.attributes["llm.usage.output_tokens"] == 7
    assert span.attributes["llm.usage.cost_usd"] == 0.0005
