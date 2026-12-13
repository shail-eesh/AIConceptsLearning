"""The chat tool-calling loop.

CONCEPT: function-calling loop + bounded repair (see docs/concepts/chat-tool-loop.md)

Flow per turn:
  1. Send the conversation (+ allowed tool schemas) to the model.
  2. If the model returns tool calls, run each through the registry, append the results as
     `tool` messages (observations), and loop.
  3. If the model returns plain text, that's the final answer — return it.

Two ADR-008 rules are enforced here (a preview of the full agent runtime in Phase 3):
  * **Bounded loop (§2):** at most `max_iterations` model rounds. On exhaustion we return a
    *partial answer with an explanation*, never a silent hang or crash.
  * **Errors as observations (§3):** a `ToolArgsError` (bad model arguments) or
    `ToolPermissionError` (disallowed tool) is serialized back to the model as the tool's
    result, so it can re-plan/repair — instead of raising. These are "errors the LLM should
    reason about", distinct from errors the runtime must handle.

Guardrails (ADR-004, F8) wrap the loop:
  * **Input gate:** before the first model call, the latest user turn is checked by the
    deterministic `is_advice_request`. A hit returns the fixed `ADVICE_REFUSAL` with
    `stopped_reason="guardrail"` and **zero** LLM calls — refusal doesn't depend on the model.
  * **Output handling:** every final text is passed through `sanitize_output` (strip HTML).

Streaming to the browser is layered on at the SSE endpoint (Step 10); the engine itself
returns a complete `ChatResult` plus the tool-invocation trace (fuel for the reasoning
panel and for tests).
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from portfoliopilot.agents.guardrail_gate import advice_guardrail_hit
from portfoliopilot.agents.tools.registry import (
    ToolArgsError,
    ToolContext,
    ToolPermissionError,
    ToolRegistry,
    ToolScope,
)
from portfoliopilot.domain.guardrails import ADVICE_REFUSAL, sanitize_output
from portfoliopilot.domain.llm import LLMProvider, Message, Role

_PARTIAL_ANSWER = (
    "I couldn't fully complete this within my step budget. Here's the information I was "
    "able to gather so far — please try rephrasing or narrowing the question."
)


@dataclass(frozen=True)
class ToolInvocation:
    """A record of one tool call — for the reasoning-trace panel and for test assertions."""

    name: str
    arguments: dict[str, Any]
    result: str
    error: str | None = None


@dataclass
class ChatResult:
    final_text: str
    invocations: list[ToolInvocation] = field(default_factory=list)
    stopped_reason: str = "completed"  # "completed" | "max_iterations" | "guardrail"
    total_cost_usd: Decimal = Decimal("0")


@dataclass(frozen=True)
class ChatEvent:
    """A streamed step of a chat turn — a tool invocation or the final answer.

    Yielded by `run_events` so the SSE endpoint can show tool calls to the user *as they
    happen* (the reasoning trace), then the final answer. `run()` consumes these to build a
    `ChatResult` for callers that just want the end state.
    """

    type: str  # "tool" | "final"
    data: dict[str, Any]


class ChatEngine:
    """Runs the bounded tool-calling loop for one user turn."""

    def __init__(
        self,
        llm: LLMProvider,
        registry: ToolRegistry,
        *,
        model: str,
        allowed_scopes: set[ToolScope],
        max_iterations: int = 6,
        max_tokens: int = 1024,
    ) -> None:
        self._llm = llm
        self._registry = registry
        self._model = model
        self._allowed = allowed_scopes
        self._max_iterations = max_iterations
        self._max_tokens = max_tokens

    @property
    def model(self) -> str:
        """The model this engine calls (for UI/trace metadata)."""
        return self._model

    async def run_events(
        self, messages: list[Message], ctx: ToolContext
    ) -> AsyncIterator[ChatEvent]:
        """Drive the loop, yielding a `ChatEvent` per tool call and one final event.

        `messages` is the full conversation so far (system + history + latest user turn);
        the caller owns memory. We copy it so the caller's list isn't mutated.
        """
        convo = list(messages)

        # Input guardrail: refuse advice requests deterministically, before any LLM call.
        latest_user = next((m for m in reversed(convo) if m.role == Role.USER), None)
        if latest_user is not None and advice_guardrail_hit(
            latest_user.content or "", surface="chat"
        ):
            yield ChatEvent(
                "final",
                {"text": ADVICE_REFUSAL, "stopped_reason": "guardrail", "cost_usd": "0"},
            )
            return

        specs = self._registry.specs(self._allowed)
        total_cost = Decimal("0")

        for _ in range(self._max_iterations):
            response = await self._llm.complete(
                convo, model=self._model, tools=specs, max_tokens=self._max_tokens
            )
            total_cost += response.usage.cost_usd
            assistant = response.message
            convo.append(assistant)

            # No tool calls => the model produced its final answer.
            if not assistant.tool_calls:
                yield ChatEvent(
                    "final",
                    {
                        # Output handling: strip HTML before it reaches any UI (ADR-004).
                        "text": sanitize_output(assistant.content or ""),
                        "stopped_reason": "completed",
                        "cost_usd": str(total_cost),
                    },
                )
                return

            # Execute each requested tool; emit an event + append the result as observation.
            for call in assistant.tool_calls:
                result_json, error = await self._invoke_tool(call.name, call.arguments, ctx)
                yield ChatEvent(
                    "tool",
                    {
                        "name": call.name,
                        "arguments": call.arguments,
                        "result": result_json,
                        "error": error,
                    },
                )
                convo.append(
                    Message(
                        role=Role.TOOL,
                        content=result_json,
                        tool_call_id=call.id,
                        name=call.name,
                    )
                )

        # Budget exhausted — emit a partial answer with an explanation, not a crash.
        yield ChatEvent(
            "final",
            {
                "text": _PARTIAL_ANSWER,
                "stopped_reason": "max_iterations",
                "cost_usd": str(total_cost),
            },
        )

    async def run(self, messages: list[Message], ctx: ToolContext) -> ChatResult:
        """Run a full turn and collect the streamed events into a `ChatResult`."""
        result = ChatResult(final_text="")
        async for event in self.run_events(messages, ctx):
            if event.type == "tool":
                result.invocations.append(
                    ToolInvocation(
                        name=event.data["name"],
                        arguments=event.data["arguments"],
                        result=event.data["result"],
                        error=event.data["error"],
                    )
                )
            elif event.type == "final":
                result.final_text = event.data["text"]
                result.stopped_reason = event.data["stopped_reason"]
                result.total_cost_usd = Decimal(event.data["cost_usd"])
        return result

    async def _invoke_tool(
        self, name: str, arguments: dict[str, Any], ctx: ToolContext
    ) -> tuple[str, str | None]:
        """Run a tool; on a recoverable error, return it as JSON for the model to see.

        Returns (result_json, error_message_or_None). ToolArgsError/ToolPermissionError are
        turned into observations (the model can re-plan); anything else is unexpected and
        propagates.
        """
        try:
            return await self._registry.invoke(name, arguments, ctx, allowed=self._allowed), None
        except (ToolArgsError, ToolPermissionError) as exc:
            # Feed the error back to the model as the tool's result (ADR-008 §3).
            return json.dumps({"error": str(exc)}), str(exc)
