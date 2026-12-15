"""LiteLLM-backed LLM provider (Gemini by default, any provider by config).

CONCEPT: llm-provider-abstraction. LiteLLM is a thin translation layer that exposes ~100
providers behind one OpenAI-shaped API. We wrap it in OUR port so the rest of the app
depends on `LLMProvider`, not on LiteLLM — if LiteLLM ever became a liability, replacing
it is one adapter. The two mapping functions below are the entire vendor seam:

  domain Message/ToolSpec  ->  OpenAI-format dicts  ->  litellm.acompletion
  litellm ModelResponse    ->  domain LLMResponse

WHY pass `api_key` explicitly instead of relying on env vars: it keeps configuration in
our typed Settings and avoids mutating global process state (important once multiple
providers coexist).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import litellm

from portfoliopilot.config import get_settings
from portfoliopilot.domain.llm import (
    LLMResponse,
    Message,
    Role,
    ToolCall,
    ToolSpec,
    Usage,
)

# LiteLLM validates params against each provider and drops unsupported ones instead of
# erroring — one less way a provider swap breaks a call.
litellm.drop_params = True


def _message_to_dict(msg: Message, *, cache: bool = False) -> dict[str, Any]:
    """Map a domain Message to the OpenAI-format dict LiteLLM expects.

    `cache=True` adds an Anthropic `cache_control` breakpoint: the provider caches the
    prompt up to and including this message (explicit prompt caching).
    """
    out: dict[str, Any] = {"role": msg.role.value}
    # Assistant tool-call turns may have null content; tool results always have content.
    out["content"] = msg.content
    if cache and msg.content:
        out["content"] = [
            {"type": "text", "text": msg.content, "cache_control": {"type": "ephemeral"}}
        ]
    if msg.tool_calls:
        out["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
            }
            for tc in msg.tool_calls
        ]
    if msg.tool_call_id is not None:
        out["tool_call_id"] = msg.tool_call_id
    if msg.name is not None:
        out["name"] = msg.name
    return out


def _is_anthropic(model: str) -> bool:
    return model.startswith("anthropic/") or model.startswith("claude")


def _messages_for(model: str, messages: Sequence[Message]) -> list[dict[str, Any]]:
    """Anthropic caching is explicit: mark the last system message (prompt + tool schemas
    are the stable prefix) and any message flagged `cache_prefix`. Gemini caches implicitly
    (best-effort, no markers), so the flags are simply ignored there."""
    if not _is_anthropic(model):
        return [_message_to_dict(m) for m in messages]
    last_system = max((i for i, m in enumerate(messages) if m.role == Role.SYSTEM), default=-1)
    return [
        _message_to_dict(m, cache=(i == last_system or m.cache_prefix))
        for i, m in enumerate(messages)
    ]


def _cached_tokens(usage_obj: Any) -> int:
    """Cache-read tokens, wherever the provider reports them."""
    details = getattr(usage_obj, "prompt_tokens_details", None)
    cached = getattr(details, "cached_tokens", None) or getattr(
        usage_obj, "cache_read_input_tokens", None
    )
    return int(cached or 0)


def _tool_to_dict(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


def _parse_tool_calls(raw_tool_calls: Any) -> tuple[ToolCall, ...]:
    """Turn LiteLLM's tool_call objects into domain ToolCalls (parsing the JSON args)."""
    if not raw_tool_calls:
        return ()
    calls: list[ToolCall] = []
    for tc in raw_tool_calls:
        raw_args = tc.function.arguments or "{}"
        try:
            args = json.loads(raw_args)
        except json.JSONDecodeError:
            # Malformed arguments are a model-output error; surface empty args and let the
            # bounded repair loop (Step 8, ADR-008 §3) re-prompt rather than crashing here.
            args = {}
        calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))
    return tuple(calls)


def _extract_cost(response: Any) -> Decimal:
    """Best-effort USD cost for the call via LiteLLM's pricing tables."""
    try:
        cost = litellm.completion_cost(completion_response=response)
        return Decimal(str(cost))
    except Exception:
        # Unknown model or missing pricing -> report 0 rather than fail the call.
        return Decimal("0")


class LiteLLMProvider:
    """Real LLM provider. Implements `LLMProvider`."""

    def __init__(self, api_key: str | None = None, reasoning_effort: str | None = None) -> None:
        # None = pick the key from Settings by model prefix (see _key_for).
        self._api_key = api_key
        self._reasoning_effort = (
            reasoning_effort
            if reasoning_effort is not None
            else get_settings().llm_reasoning_effort
        )

    def _key_for(self, model: str) -> str:
        """The API key for this model's vendor (gemini/* → Google, anthropic/* → Anthropic)."""
        if self._api_key is not None:
            return self._api_key
        settings = get_settings()
        if _is_anthropic(model):
            return settings.anthropic_api_key
        return settings.google_api_key

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": _messages_for(model, messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "api_key": self._key_for(model),
        }
        # Thinking control is vendor-specific; we only set it where we've verified it (Gemini).
        if model.startswith("gemini/") and self._reasoning_effort:
            kwargs["reasoning_effort"] = self._reasoning_effort
        if tools:
            kwargs["tools"] = [_tool_to_dict(t) for t in tools]

        response = await litellm.acompletion(**kwargs)

        choice = response.choices[0]
        raw = choice.message
        assistant = Message(
            role=Role.ASSISTANT,
            content=raw.content,
            tool_calls=_parse_tool_calls(getattr(raw, "tool_calls", None)),
        )
        usage_obj = response.usage
        usage = Usage(
            input_tokens=getattr(usage_obj, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage_obj, "completion_tokens", 0) or 0,
            cached_input_tokens=_cached_tokens(usage_obj),
            cost_usd=_extract_cost(response),
        )
        return LLMResponse(
            message=assistant,
            model=response.model or model,
            usage=usage,
            finish_reason=choice.finish_reason,
        )
