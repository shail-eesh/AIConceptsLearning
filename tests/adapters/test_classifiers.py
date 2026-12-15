"""Classifier adapters with fake clients — request shape and failure handling, offline."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai.decisions import ChoiceAnswer

from portfoliopilot.adapters.classifier.gemini_decisions import GeminiDecisionsClassifier
from portfoliopilot.adapters.classifier.llm_classifier import LLMClassifier
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.domain.guardrails import ADVICE_INPUT_CHECK
from portfoliopilot.domain.llm import LLMResponse, Message, Role, Usage


class _FakeDecisions:
    def __init__(self, answers: dict[str, Any]) -> None:
        self.sent: dict[str, Any] = {}
        self._answers = answers

    async def create(self, **kwargs: Any) -> Any:
        self.sent = kwargs
        usage = SimpleNamespace(total_input_tokens=150)
        return SimpleNamespace(answers=self._answers, usage=usage)


def _client(answers: dict[str, Any]) -> tuple[Any, _FakeDecisions]:
    decisions = _FakeDecisions(answers)
    return SimpleNamespace(aio=SimpleNamespace(decisions=decisions)), decisions


async def test_decisions_sends_one_choice_question_and_prices_tokens() -> None:
    answer = ChoiceAnswer(
        choice="advice", confidence=0.97, probabilities={"advice": 0.97, "not_advice": 0.03}
    )
    client, fake = _client({"q": answer})
    result = await GeminiDecisionsClassifier("k", client=client).classify(
        "Can I long TCS now?", ADVICE_INPUT_CHECK
    )
    question = fake.sent["questions"]["q"]
    assert question.criteria == ADVICE_INPUT_CHECK.options
    assert fake.sent["input"] == "Can I long TCS now?"
    assert result.label == "advice" and result.probability("advice") == pytest.approx(0.97)
    assert result.cost_usd == Decimal("150") * Decimal("0.10") / Decimal(1_000_000)


async def test_decisions_without_a_choice_answer_raises() -> None:
    client, _ = _client({})
    with pytest.raises(ValueError):
        await GeminiDecisionsClassifier("k", client=client).classify("x", ADVICE_INPUT_CHECK)


def _reply(text: str) -> FakeLLMProvider:
    return FakeLLMProvider(
        [LLMResponse(message=Message(role=Role.ASSISTANT, content=text), model="m", usage=Usage())]
    )


async def test_llm_classifier_parses_label_and_reason() -> None:
    llm = _reply('{"label": "advice", "reason": "asks whether to go long"}')
    result = await LLMClassifier(llm, "m", "sys").classify("Can I long TCS?", ADVICE_INPUT_CHECK)
    assert result.probabilities == {"advice": 1.0, "not_advice": 0.0}
    assert "long" in result.reason


async def test_llm_classifier_rejects_unknown_labels() -> None:
    with pytest.raises(ValueError):
        await LLMClassifier(_reply('{"label": "maybe"}'), "m", "sys").classify(
            "x", ADVICE_INPUT_CHECK
        )
