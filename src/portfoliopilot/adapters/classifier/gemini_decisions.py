"""Gemini Decisions — a discriminative "decision model" as a guardrail classifier.

CONCEPT: decision models (see docs/concepts/guardrails-semantic-cache.md, ADR-010)

A chat model *writes* an answer token by token; a decision model *scores* a fixed set of
options in one pass and returns a probability for each. For a guardrail that's exactly the
right shape: nothing to parse (it can only return one of our labels), a probability we can
threshold, no output tokens billed, and ~0.3-0.5 s per call.

Uses the official `google-genai` SDK (`client.aio.decisions.create`), because Google
documents the SDK call rather than the raw REST body. Request shape (verified live):
    input=<text>, questions={"q": {"type": "choice", "instructions": ..., "criteria": {...}}}
Response: `answers["q"].choice`, `.confidence`, `.probabilities` (one per option, sum to 1),
and `usage.total_input_tokens` (output is always 0).

Pricing is not returned by the API, so cost is computed from tokens at the published rate
($0.10 per 1M input tokens, Google codelab "Getting started with Discriminative models").
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from google import genai
from google.genai.decisions import ChoiceAnswer, ChoiceQuestion

from portfoliopilot.domain.guardrails import ClassifierCheck, ClassifierResult

_PRICE_PER_M_INPUT = Decimal("0.10")


class GeminiDecisionsClassifier:
    """Implements `TextClassifier` with `gemini-decision-1`."""

    def __init__(
        self, api_key: str, model: str = "gemini-decision-1", client: Any | None = None
    ) -> None:
        self._model = model
        self._client = client or genai.Client(
            api_key=api_key, http_options={"api_version": "v1beta"}
        )

    @property
    def name(self) -> str:
        return f"Gemini Decisions ({self._model})"

    async def classify(self, text: str, check: ClassifierCheck) -> ClassifierResult:
        question = ChoiceQuestion.model_validate(
            {"type": "choice", "instructions": check.instructions, "criteria": check.options}
        )
        response = await self._client.aio.decisions.create(
            model=self._model, input=text, questions={"q": question}
        )
        answer = (response.answers or {}).get("q")
        if not isinstance(answer, ChoiceAnswer) or not answer.probabilities:
            raise ValueError(f"decision model returned no choice answer: {answer!r:.200}")
        probabilities = {str(k): float(v) for k, v in dict(answer.probabilities).items()}
        unknown = set(probabilities) - set(check.options)
        if unknown:
            raise ValueError(f"decision model returned unknown labels: {sorted(unknown)}")
        tokens = int(getattr(response.usage, "total_input_tokens", 0) or 0)
        return ClassifierResult(
            probabilities=probabilities,
            model=self._model,
            input_tokens=tokens,
            cost_usd=Decimal(tokens) * _PRICE_PER_M_INPUT / Decimal(1_000_000),
        )
