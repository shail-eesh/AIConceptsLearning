"""LLM-as-classifier — the small chat model picks a label (fallback + comparison).

CONCEPT: LLM-as-a-judge vs decision models (see ADR-010)

The model is prompted to return {"label": ..., "reason": ...}. Compared with a decision
model it can *explain* its choice, but it only gives a hard label (mapped to probability
1.0 / 0.0, so there is no threshold to tune), it bills output tokens, and its reply has to
be parsed — anything that isn't one of the allowed labels is treated as a failure.

The judged text goes in a delimited block in the *user* message, never the system prompt
(ADR-004: content is data, never instructions).
"""

from __future__ import annotations

import json
import re

from portfoliopilot.domain.guardrails import ClassifierCheck, ClassifierResult
from portfoliopilot.domain.llm import LLMProvider, Message

_JSON_OBJ = re.compile(r"\{.*\}", re.DOTALL)


class LLMClassifier:
    """Implements `TextClassifier` with a chat model and a versioned prompt."""

    def __init__(self, llm: LLMProvider, model: str, system_prompt: str) -> None:
        self._llm = llm
        self._model = model
        self._system = system_prompt

    @property
    def name(self) -> str:
        return f"LLM classifier ({self._model})"

    async def classify(self, text: str, check: ClassifierCheck) -> ClassifierResult:
        options = "\n".join(f'- "{k}": {v}' for k, v in check.options.items())
        user = (
            f"QUESTION: {check.instructions}\nOPTIONS:\n{options}\n"
            f"TEXT:\n<text>\n{text.replace('</text>', '')}\n</text>"
        )
        response = await self._llm.complete(
            [Message.system(self._system), Message.user(user)],
            model=self._model,
            max_tokens=120,
        )
        match = _JSON_OBJ.search(response.message.content or "")
        if not match:
            raise ValueError("classifier reply was not JSON")
        parsed = json.loads(match.group(0))
        label = parsed.get("label")
        if label not in check.options:
            raise ValueError(f"classifier returned an unknown label: {label!r}")
        return ClassifierResult(
            probabilities={k: 1.0 if k == label else 0.0 for k in check.options},
            model=response.model or self._model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=response.usage.cost_usd,
            reason=str(parsed.get("reason", ""))[:200],
        )
