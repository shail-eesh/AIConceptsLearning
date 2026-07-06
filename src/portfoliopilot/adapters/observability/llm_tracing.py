"""Tracing decorator for the LLM provider.

CONCEPT: observability-otel + LLM-native telemetry. Wraps any `LLMProvider` in a span named
`llm.complete` carrying the model, token counts, USD cost, and finish reason as attributes.
Because it's a decorator over the port (like `LoggingLLMProvider`), it composes: the real
stack is `LoggingLLMProvider(TracingLLMProvider(LiteLLMProvider()))` — logs *and* a span per
call, with zero changes to any call site.

This span is also the exact hook where a **Langfuse** generation would be recorded (model,
tokens, cost, prompt version) linked to the OTel trace id — the ADR-005 LLM-native layer.
It's left as a documented drop-in so the app needs no Langfuse account to run.
"""

from __future__ import annotations

from collections.abc import Sequence

from opentelemetry.trace import StatusCode

from portfoliopilot.adapters.observability.tracing import get_tracer
from portfoliopilot.domain.llm import LLMProvider, LLMResponse, Message, ToolSpec


class TracingLLMProvider:
    """Wraps an LLMProvider, emitting one OTel span per call. Implements `LLMProvider`."""

    def __init__(self, inner: LLMProvider) -> None:
        self._inner = inner

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        tracer = get_tracer()
        with tracer.start_as_current_span("llm.complete") as span:
            span.set_attribute("llm.request.model", model)
            span.set_attribute("llm.request.n_messages", len(messages))
            span.set_attribute("llm.request.n_tools", len(tools) if tools else 0)
            try:
                response = await self._inner.complete(
                    messages,
                    model=model,
                    tools=tools,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(StatusCode.ERROR)
                raise
            usage = response.usage
            span.set_attribute("llm.response.model", response.model)
            span.set_attribute("llm.usage.input_tokens", usage.input_tokens)
            span.set_attribute("llm.usage.output_tokens", usage.output_tokens)
            span.set_attribute("llm.usage.cost_usd", float(usage.cost_usd))
            span.set_attribute("llm.response.finish_reason", response.finish_reason or "")
            return response
