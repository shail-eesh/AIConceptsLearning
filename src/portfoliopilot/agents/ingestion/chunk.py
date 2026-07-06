"""Deterministic chunker.

CONCEPT: chunking strategies (see docs/concepts/contextual-retrieval.md)

Splits a document into overlapping chunks on paragraph boundaries, packing paragraphs up to
a character budget. Overlap carries a little context across boundaries so a sentence split
across chunks is still retrievable from either side. This is *deterministic code* — the LLM
never chunks (hard rule #6); it only later adds situating context to each chunk.

Trade-offs (documented): fixed char budget is simple but blind to semantic structure; a
heading-aware or token-aware splitter is the upgrade path. Overlap improves recall at the
cost of some duplication/storage.
"""

from __future__ import annotations

import re

from portfoliopilot.domain.rag import Chunk

_PARA_SPLIT = re.compile(r"\n\s*\n")
# A line that looks like a heading (short, no trailing period) becomes the chunk's section.
_HEADING = re.compile(r"^(?P<h>[A-Z][A-Za-z0-9 ,&\-]{2,60})\s*$")


def chunk_document(full_text: str, *, max_chars: int = 1000, overlap_paras: int = 1) -> list[Chunk]:
    """Split `full_text` into overlapping `Chunk`s (context filled in later)."""
    paragraphs = [p.strip() for p in _PARA_SPLIT.split(full_text) if p.strip()]
    if not paragraphs:
        return []

    chunks: list[Chunk] = []
    buffer: list[str] = []
    current_section: str | None = None
    ordinal = 0

    def flush() -> None:
        nonlocal ordinal, buffer
        if not buffer:
            return
        text = "\n\n".join(buffer).strip()
        if text:
            chunks.append(Chunk(text=text, ordinal=ordinal, section=current_section))
            ordinal += 1

    for para in paragraphs:
        heading = _HEADING.match(para)
        if heading:
            current_section = heading.group("h").strip()
        buffer.append(para)
        if sum(len(p) for p in buffer) >= max_chars:
            flush()
            # Carry the last `overlap_paras` paragraphs into the next chunk for continuity.
            buffer = buffer[-overlap_paras:] if overlap_paras else []
    flush()
    return chunks
