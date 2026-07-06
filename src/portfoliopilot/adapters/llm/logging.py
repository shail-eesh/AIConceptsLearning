"""Cost/token/latency logging decorator for any LLMProvider.

CONCEPT: cost as a first-class NFR + the decorator pattern
(see docs/concepts/llm-provider-abstraction.md)

`LoggingLLMProvider` wraps another `LLMProvider` and logs one structured record per call
— model, tokens, USD cost, latency, and how many tools were offered. It IS an
`LLMProvider` itself, so it composes transparently: callers can't tell they're talking to
the logging layer. This is the decorator pattern applied to a port.

This is the groundwork for ADR-005 observability. In Week C the same seam gains an OTel
span and a Langfuse generation; today it emits a structured log line so cost is visible
from the very first LLM call — you can't manage what you don't measure.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence

from portfoliopilot.domain.llm import LLMProvider, LLMResponse, Message, ToolSpec

logger = logging.getLogger("portfoliopilot.llm.cost")


class LoggingLLMProvider:
    """Wraps an LLMProvider, logging usage for every call. Implements `LLMProvider`."""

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
        start = time.perf_counter()
        response = await self._inner.complete(
            messages,
            model=model,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        latency_ms = (time.perf_counter() - start) * 1000
        usage = response.usage
        # `extra` keys become structured fields for log processors / dashboards later.
        logger.info(
            "llm_call model=%s in=%d out=%d cost_usd=%s latency_ms=%.0f tools=%d",
            response.model,
            usage.input_tokens,
            usage.output_tokens,
            usage.cost_usd,
            latency_ms,
            len(tools) if tools else 0,
            extra={
                "llm_model": response.model,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cost_usd": str(usage.cost_usd),
                "latency_ms": round(latency_ms),
                "finish_reason": response.finish_reason,
            },
        )
        return response
