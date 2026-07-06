"""Document parsing + prompt-injection screening at ingestion.

CONCEPT: document parsing + injection defense (see docs/concepts/contextual-retrieval.md,
docs/concepts/auth-ratelimit.md for the security angle)

`parse_pdf` extracts text page by page. `scan_for_injection` flags chunks that look like they
try to hijack the model ("ignore previous instructions", "you are now…") — because a filing
PDF is untrusted input and ingested text is DATA, never instructions (ADR-004). We flag (and
log), not silently drop, so a human can review; downstream the text is always wrapped in a
delimited data block, so even un-flagged injections can't take effect.
"""

from __future__ import annotations

import re
from pathlib import Path

# Heuristic markers of an instruction-injection attempt embedded in document text.
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?(above|previous|prior)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"new\s+instructions?\s*:", re.IGNORECASE),
]


def parse_pdf(path: str | Path) -> str:
    """Extract text from a PDF, one page separated by blank lines."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    return "\n\n".join(p for p in pages if p)


def scan_for_injection(text: str) -> list[str]:
    """Return the injection-like snippets found in `text` (empty = clean)."""
    hits: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        for match in pattern.finditer(text):
            start = max(0, match.start() - 20)
            end = min(len(text), match.end() + 20)
            hits.append(text[start:end].strip())
    return hits
