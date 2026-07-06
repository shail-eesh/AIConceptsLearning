"""Tests for the LLM provider abstraction.

The fake and the logging decorator are unit-tested offline (no key, no network). The real
LiteLLM+Gemini call is a single integration smoke test that self-skips without a key.
"""

from __future__ import annotations

import logging
from decimal import Decimal

import pytest

from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.llm.logging import LoggingLLMProvider
from portfoliopilot.config import get_settings
from portfoliopilot.domain.llm import (
    LLMProvider,
    LLMResponse,
    Message,
    Role,
    ToolCall,
    Usage,
)


def _port_conformance() -> list[LLMProvider]:
    # Static (mypy) proof the fake + decorator satisfy the port.
    fake = FakeLLMProvider.text("hi")
    return [fake, LoggingLLMProvider(fake)]


class TestFakeLLMProvider:
    async def test_replays_scripted_text_in_order(self) -> None:
        provider = FakeLLMProvider.text("first", "second")
        r1 = await provider.complete([Message.user("a")], model="m")
        r2 = await provider.complete([Message.user("b")], model="m")
        assert r1.message.content == "first"
        assert r2.message.content == "second"

    async def test_records_calls_for_assertions(self) -> None:
        provider = FakeLLMProvider.text("ok")
        await provider.complete([Message.system("sys"), Message.user("q")], model="big")
        assert provider.calls[0]["model"] == "big"
        assert len(provider.calls[0]["messages"]) == 2  # type: ignore[arg-type]

    async def test_raises_when_script_exhausted(self) -> None:
        provider = FakeLLMProvider.text("only one")
        await provider.complete([Message.user("a")], model="m")
        with pytest.raises(AssertionError, match="ran out of scripted responses"):
            await provider.complete([Message.user("b")], model="m")

    async def test_can_script_tool_calls(self) -> None:
        scripted = LLMResponse(
            message=Message(
                role=Role.ASSISTANT,
                tool_calls=(ToolCall(id="c1", name="get_holdings", arguments={}),),
            ),
            model="fake/model",
            usage=Usage(),
        )
        provider = FakeLLMProvider([scripted])
        resp = await provider.complete([Message.user("show holdings")], model="m")
        assert resp.message.tool_calls[0].name == "get_holdings"


class TestLoggingDecorator:
    async def test_logs_usage_and_passes_response_through(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        inner = FakeLLMProvider(
            [
                LLMResponse(
                    message=Message(role=Role.ASSISTANT, content="hello"),
                    model="fake/model",
                    usage=Usage(input_tokens=100, output_tokens=20, cost_usd=Decimal("0.0003")),
                    finish_reason="stop",
                )
            ]
        )
        provider = LoggingLLMProvider(inner)
        with caplog.at_level(logging.INFO, logger="portfoliopilot.llm.cost"):
            resp = await provider.complete([Message.user("hi")], model="fake/model")

        # Response passes through unchanged (transparent decorator).
        assert resp.message.content == "hello"
        # A structured cost record was emitted.
        record = caplog.records[0]
        assert record.input_tokens == 100  # type: ignore[attr-defined]
        assert record.cost_usd == "0.0003"  # type: ignore[attr-defined]


class TestLiteLLMGeminiIntegration:
    @pytest.mark.integration
    async def test_live_gemini_completion(self) -> None:
        # Skips unless a Gemini key is configured. Exercises the real vendor seam.
        if not get_settings().google_api_key:
            pytest.skip("GOOGLE_API_KEY not set — skipping live Gemini call")

        from portfoliopilot.adapters.llm.litellm_provider import LiteLLMProvider

        provider = LiteLLMProvider()
        resp = await provider.complete(
            [Message.user("Reply with exactly the word: pong")],
            model=get_settings().llm_small_model,
            max_tokens=16,
        )
        assert resp.message.content is not None
        assert "pong" in resp.message.content.lower()
