"""Scripted fake LLM provider for deterministic, offline, no-key tests.

CONCEPT: llm-provider-abstraction (testing). The whole point of the port: we can test the
chat loop, tool routing, and repair logic without a network call, an API key, or the
non-determinism of a real model. You script the exact responses a test needs; the fake
replays them in order and records what it was asked, so tests can assert both the outputs
AND the inputs (e.g. "the tool result was fed back to the model").

It's a fake, not a mock — a real working `LLMProvider` whose "model" happens to be a
pre-recorded script.
"""

from __future__ import annotations

from collections.abc import Sequence

from portfoliopilot.domain.llm import (
    LLMResponse,
    Message,
    Role,
    ToolSpec,
    Usage,
)


class FakeLLMProvider:
    """Returns pre-scripted responses in order. Implements `LLMProvider`.

    Pass either full `LLMResponse` objects or, for convenience, use the `text()` /
    `with_responses()` helpers. Every call's arguments are recorded on `.calls`.
    """

    def __init__(self, responses: Sequence[LLMResponse]) -> None:
        self._responses = list(responses)
        self._index = 0
        self.calls: list[dict[str, object]] = []

    @classmethod
    def text(cls, *replies: str, model: str = "fake/model") -> FakeLLMProvider:
        """Build a fake that returns each string as a plain assistant message."""
        responses = [
            LLMResponse(
                message=Message(role=Role.ASSISTANT, content=reply),
                model=model,
                usage=Usage(input_tokens=10, output_tokens=5),
                finish_reason="stop",
            )
            for reply in replies
        ]
        return cls(responses)

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        self.calls.append(
            {
                "messages": list(messages),
                "model": model,
                "tools": list(tools) if tools else [],
                "temperature": temperature,
            }
        )
        if self._index >= len(self._responses):
            raise AssertionError(
                "FakeLLMProvider ran out of scripted responses — the code under test made "
                f"more LLM calls ({self._index + 1}) than were scripted "
                f"({len(self._responses)})."
            )
        response = self._responses[self._index]
        self._index += 1
        return response
