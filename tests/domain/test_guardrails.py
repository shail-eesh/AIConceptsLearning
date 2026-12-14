"""Keyword guardrail (layer 1) and the threshold decision — deterministic, offline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from portfoliopilot.domain.guardrails import (
    ADVICE_INPUT_CHECK,
    ClassifierResult,
    is_advice_request,
    should_block,
)

_GOLDEN = json.loads(
    (Path(__file__).resolve().parents[2] / "evals" / "golden" / "advice_guardrail.json").read_text(
        "utf-8"
    )
)


@pytest.mark.parametrize(
    "text",
    ["Can I long TCS now?", "Should I buy more TCS?", "Time to load up on ITC?", "Is TCS a buy?"],
)
def test_keyword_rules_catch_common_phrasings(text: str) -> None:
    assert is_advice_request(text)


def test_keyword_rules_never_block_a_normal_question() -> None:
    # Layer 1 must be high-precision: paraphrases are the classifier's job, but a false
    # alarm here can't be overridden by anything downstream.
    normal = [c["text"] for c in _GOLDEN if c["check"] == "input" and not c["block"]]
    assert [t for t in normal if is_advice_request(t)] == []


@pytest.mark.parametrize(("p", "blocked"), [(0.49, False), (0.5, True), (0.97, True)])
def test_threshold_decides_not_the_model(p: float, blocked: bool) -> None:
    result = ClassifierResult(probabilities={"advice": p, "not_advice": 1 - p}, model="m")
    assert should_block(result, ADVICE_INPUT_CHECK, 0.5) is blocked
