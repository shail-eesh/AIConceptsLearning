"""Numeric provenance: every number the program prints must come from a tool result.

CONCEPT: code-mode-mcp, defense in depth for hard rule 1 (ADR-009)

The sandbox language already has no arithmetic (see `sandbox.py`). That is the *primary*
control. This is the *independent* second control, checked on the program's output before
it ever reaches the model:

    numbers(output)  ⊆  numbers(tool results of this execution)

If the program printed a figure that no deterministic tool returned, for example a number
it wrote as a literal, the output is withheld and the model is told to repair it. So even
a future interpreter bug that let arithmetic slip through could not smuggle a computed
figure into the answer.

Limits, stated honestly: this is set membership on digit strings, not dataflow tracking.
A literal that happens to equal some number in a tool result passes. That is why it's the
backstop and not the primary control. Dataflow taint tracking is the documented upgrade
(ADR-009, "Alternatives").
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# Digit runs with an optional decimal part. Signs are ignored on purpose: "-1.5" and "1.5"
# share provenance, and dates ("2025-08-14") must not produce negative tokens.
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")


def numbers_in(text: str) -> set[str]:
    return set(_NUMBER_RE.findall(text))


def unprovenanced_numbers(output: str, observations: Iterable[str]) -> list[str]:
    """Numbers in `output` that appear in none of `observations` (sorted, de-duplicated)."""
    allowed: set[str] = set()
    for obs in observations:
        allowed |= numbers_in(obs)
    return sorted(numbers_in(output) - allowed)
