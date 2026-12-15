"""Offline answer templates: presentation only, numbers come from the tools untouched."""

from __future__ import annotations

from decimal import Decimal

from portfoliopilot.adapters.rerank import LexicalReranker
from portfoliopilot.agents.orchestrator.answers import _inr, _pct
from portfoliopilot.domain.rag import RetrievedChunk


def test_inr_uses_indian_grouping() -> None:
    assert _inr("408529.65") == "₹4,08,529.65"
    assert _inr(Decimal("-1020")) == "-₹1,020.00"
    assert _inr("12345678.9") == "₹1,23,45,678.90"
    assert _inr("999") == "₹999.00"


def test_pct_signs_positive_values() -> None:
    assert _pct("19.20") == "+19.20%"
    assert _pct("-3.57") == "-3.57%"


async def test_reranker_prefers_rare_topic_terms() -> None:
    def hit(text: str) -> RetrievedChunk:
        return RetrievedChunk(text=text, score=0.0, ticker="X", document_title="Doc")

    chunks = [
        hit("Infosys Limited. The company reported results for the year."),
        hit("Operating margin was 21.1% within the margin band."),
        hit("The company hired staff in the year."),
    ]
    top = await LexicalReranker().rerank("what about margins", chunks, top_k=2)
    assert "21.1%" in top[0].text
