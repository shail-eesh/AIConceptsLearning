"""Guardrail gate — runs the pure domain guardrails at agent entry points, with tracing.

CONCEPT: guardrails (see docs/concepts/guardrails-semantic-cache.md)

`domain/guardrails.py` holds the *pure* decision (`is_advice_request`). This thin wrapper is
the *application* of that decision at a pipeline entry point: it records the outcome on an
OTel span so a refusal is visible in traces ("why did this request cost $0 and make no LLM
call?") and countable on a dashboard (guardrail hit rate per surface).

Why a separate module and not inside the domain: the domain stays I/O-free (no tracing); the
agents layer owns orchestration concerns. We use the vendor-neutral `opentelemetry.trace` API
directly — it's a no-op until a TracerProvider is installed, so tests/offline runs are free.
"""

from __future__ import annotations

from opentelemetry import trace

from portfoliopilot.domain.guardrails import is_advice_request

_tracer = trace.get_tracer("portfoliopilot")

ADVICE_GUARDRAIL = "advice_refusal"


def advice_guardrail_hit(text: str, *, surface: str) -> bool:
    """Return True if `text` must be refused as investment advice (deterministic).

    Emits a `guardrail.check` span with `guardrail.name`, `guardrail.surface`
    ("chat" | "ask") and `guardrail.hit`, so every decision — hit or pass — is traced.
    """
    with _tracer.start_as_current_span("guardrail.check") as span:
        hit = is_advice_request(text)
        span.set_attribute("guardrail.name", ADVICE_GUARDRAIL)
        span.set_attribute("guardrail.surface", surface)
        span.set_attribute("guardrail.hit", hit)
        return hit
