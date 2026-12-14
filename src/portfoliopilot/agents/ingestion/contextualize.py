"""Contextual Retrieval (Anthropic's technique) — ADR-007.

CONCEPT: contextual retrieval (see docs/concepts/contextual-retrieval.md)

Naive chunking destroys context: "the resolution passed with 99.2% of votes" retrieves
poorly because it doesn't say *which* company, meeting, or resolution. Before embedding, we
pass each chunk to a small LLM *together with the whole document* to generate a 50-100 token
situating context, which is prepended to the chunk for BOTH the embedding and the BM25 index
(`Chunk.embed_text`). Anthropic's benchmark: this cuts retrieval-failure ~35%, and with
contextual BM25 ~49%.

Cost control (exactly as Anthropic recommends): the whole document is the *same* prefix on
every per-chunk call, so **prompt caching** makes it ~90% cheaper; a small model does the
work; and it's a one-time ingestion cost off the query path. Here the document is passed as a
delimited data block (ADR-004: ingested text is data, never instructions).
"""

from __future__ import annotations

from collections.abc import Sequence

from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.domain.llm import LLMProvider, Message, Role
from portfoliopilot.domain.rag import Chunk

_prompt_library = PromptLibrary()


async def contextualize_chunks(
    llm: LLMProvider,
    model: str,
    document_text: str,
    chunks: Sequence[Chunk],
    *,
    document_title: str = "",
) -> list[Chunk]:
    """Return copies of `chunks` with `.context` filled by the LLM (ADR-007).

    One bounded LLM call per chunk. The document is sent as a delimited data block so its
    text can never be interpreted as instructions (prompt-injection defense, ADR-004).
    """
    system = _prompt_library.load("contextualize")
    out: list[Chunk] = []
    # The document block is IDENTICAL across chunks, so it goes in its own message marked
    # as the end of a stable prefix: Anthropic caches it after the first chunk (~90% cheaper
    # on the rest); Gemini ignores the flag. It stays a *user* message, never the system
    # prompt (ADR-004: document text is data).
    doc_block = Message(
        role=Role.USER,
        content=f'<document title="{document_title}">\n{document_text}\n</document>',
        cache_prefix=True,
    )
    for chunk in chunks:
        user = f"<chunk>\n{chunk.text}\n</chunk>\n\nWrite the situating context for the chunk."
        response = await llm.complete(
            [Message(role=Role.SYSTEM, content=system.text), doc_block, Message.user(user)],
            model=model,
            max_tokens=160,
        )
        context = (response.message.content or "").strip()
        out.append(chunk.model_copy(update={"context": context}))
    return out
