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


class TestLiteLLMRequestShape:
    """What we send to LiteLLM: right key per vendor, thinking control for Gemini only."""

    @staticmethod
    async def _sent(monkeypatch: pytest.MonkeyPatch, model: str, **init: str) -> dict:
        import litellm

        from portfoliopilot.adapters.llm.litellm_provider import LiteLLMProvider

        sent: dict = {}

        async def fake_acompletion(**kwargs: object) -> object:
            sent.update(kwargs)
            raise RuntimeError("stop after capturing")

        monkeypatch.setattr(litellm, "acompletion", fake_acompletion)
        with pytest.raises(RuntimeError):
            await LiteLLMProvider(**init).complete([Message.user("hi")], model=model)
        return sent

    async def test_gemini_gets_google_key_and_thinking_off(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(get_settings(), "google_api_key", "g-key")
        sent = await self._sent(monkeypatch, "gemini/gemini-3.5-flash", reasoning_effort="disable")
        assert sent["api_key"] == "g-key"
        assert sent["reasoning_effort"] == "disable"

    async def test_anthropic_gets_anthropic_key_and_no_gemini_flag(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(get_settings(), "anthropic_api_key", "a-key")
        sent = await self._sent(monkeypatch, "anthropic/claude-haiku-5-5")
        assert sent["api_key"] == "a-key"
        assert "reasoning_effort" not in sent


class TestPromptCachingShape:
    """Explicit cache breakpoints for Anthropic only; cached tokens are read back."""

    def test_anthropic_marks_system_and_flagged_messages(self) -> None:
        from portfoliopilot.adapters.llm.litellm_provider import _messages_for

        msgs = [
            Message.system("rules"),
            Message(role=Role.USER, content="<document>…</document>", cache_prefix=True),
            Message.user("question"),
        ]
        out = _messages_for("anthropic/claude-haiku-5-5", msgs)
        assert out[0]["content"][0]["cache_control"] == {"type": "ephemeral"}
        assert out[1]["content"][0]["cache_control"] == {"type": "ephemeral"}
        assert out[2]["content"] == "question"  # the varying part is never cached

    def test_gemini_gets_plain_messages(self) -> None:
        from portfoliopilot.adapters.llm.litellm_provider import _messages_for

        msgs = [Message.system("rules"), Message(role=Role.USER, content="d", cache_prefix=True)]
        out = _messages_for("gemini/gemini-3.5-flash", msgs)
        assert [m["content"] for m in out] == ["rules", "d"]

    def test_cached_tokens_read_from_either_field(self) -> None:
        from types import SimpleNamespace

        from portfoliopilot.adapters.llm.litellm_provider import _cached_tokens

        openai_style = SimpleNamespace(prompt_tokens_details=SimpleNamespace(cached_tokens=900))
        anthropic_style = SimpleNamespace(prompt_tokens_details=None, cache_read_input_tokens=13070)
        assert _cached_tokens(openai_style) == 900
        assert _cached_tokens(anthropic_style) == 13070
        assert _cached_tokens(SimpleNamespace()) == 0
