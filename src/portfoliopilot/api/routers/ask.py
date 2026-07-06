"""Tier-3 RAG endpoint: GET /v1/ask?q=...&ticker=...

CONCEPT: three-tier retrieval in action (ADR-002). This is the Tier-3 path exposed directly;
the Phase-4 orchestrator will route between Tier-1/2/3 automatically. Returns a grounded,
cited answer or a refusal for out-of-corpus questions.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from portfoliopilot.agents.rag.service import RagService
from portfoliopilot.api.dependencies import enforce_rate_limit, get_rag_service
from portfoliopilot.domain.rag import RagAnswer

router = APIRouter(prefix="/v1/ask", tags=["rag"])


@router.get("", response_model=RagAnswer, dependencies=[Depends(enforce_rate_limit)])
async def ask(
    q: str,
    ticker: str | None = None,
    rag: RagService = Depends(get_rag_service),
) -> RagAnswer:
    return await rag.answer(q, ticker=ticker)
