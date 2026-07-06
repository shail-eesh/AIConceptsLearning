"""Eval gate CLI: run the golden set against the live model, fail if below threshold.

Usage:  uv run python -m evals.run
Exit code 0 if accuracy >= threshold, else 1 — this is the CI gate (ADR-006). A prompt or
model change that drops accuracy blocks the pipeline, the LLM-era equivalent of a test gate.

Needs a model key (GOOGLE_API_KEY). Without one it prints a notice and exits 0 (skipped), so
local runs and forks without a key aren't blocked; CI runs the gate only when the secret is
present.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from evals.runner import GoldenCase, evaluate
from portfoliopilot.adapters.llm.litellm_provider import LiteLLMProvider
from portfoliopilot.config import get_settings

_GOLDEN = Path(__file__).resolve().parent / "golden" / "f1_f2.json"
_THRESHOLD = 0.80  # accuracy must be >= this to pass the gate


def _load_cases() -> list[GoldenCase]:
    data = json.loads(_GOLDEN.read_text("utf-8"))
    return [GoldenCase.model_validate(item) for item in data]


async def _main() -> int:
    settings = get_settings()
    if not settings.google_api_key:
        print("SKIP: no GOOGLE_API_KEY set — eval gate skipped (not a failure).")
        return 0

    cases = _load_cases()
    report = await evaluate(LiteLLMProvider(), cases, model=settings.llm_large_model)

    print(
        f"\nEval results ({report.n_passed}/{len(report.results)} passed, "
        f"accuracy={report.accuracy:.0%}, threshold={_THRESHOLD:.0%}):"
    )
    for result in report.results:
        mark = "PASS" if result.passed else "FAIL"
        print(f"  [{mark}] {result.id}")
        for reason in result.reasons:
            print(f"          - {reason}")

    if report.accuracy < _THRESHOLD:
        print("\nEVAL GATE FAILED: accuracy below threshold.")
        return 1
    print("\nEval gate passed.")
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
