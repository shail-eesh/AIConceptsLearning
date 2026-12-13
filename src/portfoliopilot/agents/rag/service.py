"""RagService — the Tier-3 query pipeline end to end.

CONCEPT: three-tier retrieval, Tier-3 (ADR-002/003). Ties the pieces together:
  embed(query) → hybrid search (parallel BM25 + vector) → rerank top-20→top-5 → cited answer.
A deterministic advice guardrail runs first: an advice question is refused before we spend
an embedding call or an LLM call (ADR-004, F8).
Kept as a small service so the orchestrator/router (Phase 4) can call it as one Tier-3 step.
"""

from __future__ import annotations

from portfoliopilot.adapters.vectorstore.chunks import HybridSearcher
from portfoliopilot.agents.guardrail_gate import advice_guardrail_hit
from portfoliopilot.agents.rag.synthesize import synthesize_answer
from portfoliopilot.domain.guardrails import ADVICE_REFUSAL
from portfoliopilot.domain.llm import LLMProvider
from portfoliopilot.domain.rag import Embedder, RagAnswer, Reranker


class RagService:
    def __init__(
        self,
        embedder: Embedder,
        searcher: HybridSearcher,
        reranker: Reranker,
        llm: LLMProvider,
        *,
        model: str,
        candidates: int = 20,
        top_k: int = 5,
    ) -> None:
        self._embedder = embedder
        self._searcher = searcher
        self._reranker = reranker
        self._llm = llm
        self._model = model
        self._candidates = candidates
        self._top_k = top_k

    async def answer(self, query: str, *, ticker: str | None = None) -> RagAnswer:
        if advice_guardrail_hit(query, surface="ask"):
            return RagAnswer(answer=ADVICE_REFUSAL, citations=[], refused=True)
        (query_vec,) = await self._embedder.embed([query])
        candidates = await self._searcher.search(
            query, query_vec, ticker=ticker, k_each=self._candidates, limit=self._candidates
        )
        top = await self._reranker.rerank(query, candidates, top_k=self._top_k)
        return await synthesize_answer(self._llm, self._model, query, top)
