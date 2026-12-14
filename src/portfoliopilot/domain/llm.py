"""LLM domain types and the `LLMProvider` port.

CONCEPT: LLM provider abstraction (see docs/concepts/llm-provider-abstraction.md)

These are the vendor-neutral shapes the application uses to talk to *any* language model.
The domain speaks in `Message`/`ToolSpec`/`LLMResponse`; a single adapter (LiteLLM)
translates to/from whatever provider is configured (Gemini by default, Anthropic/OpenAI
later). Nothing here imports a provider SDK — that's the whole point (ADR-006, hard rule:
"LLM access only through the provider abstraction").

The message shape mirrors the widely-used OpenAI chat format (system/user/assistant/tool
+ tool calls) because LiteLLM normalizes every provider to it — so this is the natural
lingua franca, not a lock-in to one vendor.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    """Who authored a message."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"  # the result of a tool call, fed back to the model


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ToolCall(_Frozen):
    """A model's request to invoke a tool (function calling)."""

    id: str  # provider-assigned id; the matching tool result references it
    name: str
    arguments: dict[str, Any]  # already parsed from the provider's JSON string


class Message(_Frozen):
    """One turn in the conversation.

    Fields beyond role/content support tool calling:
      * assistant messages may carry `tool_calls` (the model wants to call tools);
      * tool messages carry `tool_call_id` (which call this result answers) + `name`.
    """

    role: Role
    content: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None
    # "Everything up to and including this message is a stable prefix." Providers with
    # explicit prompt caching (Anthropic) cache it; others ignore the flag. See
    # docs/concepts/prompt-versioning-caching.md.
    cache_prefix: bool = False

    @classmethod
    def system(cls, content: str) -> Message:
        return cls(role=Role.SYSTEM, content=content)

    @classmethod
    def user(cls, content: str) -> Message:
        return cls(role=Role.USER, content=content)


class ToolSpec(_Frozen):
    """A tool advertised to the model: name, description, JSON-Schema parameters."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema object describing the arguments


class Usage(_Frozen):
    """Token counts and cost for one LLM call — the atoms of cost observability."""

    input_tokens: int = 0
    output_tokens: int = 0
    # Input tokens served from the provider's prompt cache (billed at a discount).
    cached_input_tokens: int = 0
    # Cost is reported by LiteLLM in USD; Decimal so we never lose fractions of a cent.
    cost_usd: Decimal = Field(default=Decimal("0"))


class LLMResponse(_Frozen):
    """The model's reply: the assistant message + which model + usage + why it stopped."""

    message: Message
    model: str
    usage: Usage
    finish_reason: str | None = None


@runtime_checkable
class LLMProvider(Protocol):
    """The port: 'something that can turn messages (+tools) into a response.'

    `model` is **required** — the caller must consciously choose the tier (small vs
    large), which keeps model tiering (ADR-003) an explicit decision at every call site
    rather than a hidden default. `temperature=0` by default: for tool routing and
    deterministic-ish behavior we want the least random output.
    """

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LLMResponse: ...
