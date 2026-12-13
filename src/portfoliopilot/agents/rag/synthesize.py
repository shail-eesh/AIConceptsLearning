"""Grounded, cited answer synthesis (+ out-of-corpus refusal).

CONCEPT: grounded citations & refusal (see docs/concepts/rag-synthesis-citations.md)

Given the reranked top chunks, build a numbered SOURCES block and ask the LLM to answer using
ONLY those sources, citing them inline. Two hallucination controls:
  * **Refusal on empty/weak retrieval** — if nothing was retrieved (or it's below a relevance
    floor), we refuse *without* calling the LLM: out-of-corpus questions must not be answered
    from parametric memory (ADR-002/004).
  * **Grounding by construction** — the prompt forbids outside knowledge and the model can
    only cite the provided sources; the returned citations are the exact filings used.
"""

from __future__ import annotations

from collections.abc import Sequence

from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.domain.guardrails import sanitize_output
from portfoliopilot.domain.llm import LLMProvider, Message, Role
from portfoliopilot.domain.rag import RagAnswer, RetrievedChunk

_prompt_library = PromptLibrary()

_REFUSAL_TEXT = "I don't have information about that in the filings I've ingested."
# Below this rerank score, treat retrieval as "no good match" and refuse.
_RELEVANCE_FLOOR = 0.01


async def synthesize_answer(
    llm: LLMProvider,
    model: str,
    query: str,
    chunks: Sequence[RetrievedChunk],
) -> RagAnswer:
    """Produce a cited answer from `chunks`, or refuse if there's nothing relevant."""
    relevant = [c for c in chunks if c.score >= _RELEVANCE_FLOOR]
    if not relevant:
        # Out-of-corpus: refuse deterministically, no LLM call.
        return RagAnswer(answer=_REFUSAL_TEXT, citations=[], refused=True)

    system = _prompt_library.load("rag_answer")
    sources = "\n\n".join(f"[{i + 1}] ({c.citation})\n{c.text}" for i, c in enumerate(relevant))
    user = f"QUESTION: {query}\n\nSOURCES:\n{sources}"
    response = await llm.complete(
        [Message(role=Role.SYSTEM, content=system.text), Message.user(user)],
        model=model,
        max_tokens=400,
    )
    # Output handling (ADR-004): strip HTML before the answer reaches any client.
    answer = sanitize_output(response.message.content or "").strip()
    refused = _REFUSAL_TEXT.lower() in answer.lower()
    citations = [] if refused else [c.citation for c in relevant]
    return RagAnswer(answer=answer or _REFUSAL_TEXT, citations=citations, refused=refused)
