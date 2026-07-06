"""Tests for reranking + grounded synthesis (offline: fake LLM, no DB)."""

from __future__ import annotations

from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.rerank import LexicalReranker
from portfoliopilot.agents.rag.synthesize import synthesize_answer
from portfoliopilot.domain.llm import LLMResponse, Message, Role, Usage
from portfoliopilot.domain.rag import RetrievedChunk


def _hit(text: str, score: float = 0.9, title: str = "Reliance FY25 AGM") -> RetrievedChunk:
    return RetrievedChunk(text=text, score=score, ticker="RELIANCE", document_title=title)


def _answer(text: str) -> FakeLLMProvider:
    return FakeLLMProvider(
        [LLMResponse(message=Message(role=Role.ASSISTANT, content=text), model="m", usage=Usage())]
    )


class TestReranker:
    async def test_orders_by_query_overlap(self) -> None:
        chunks = [
            _hit("The plant opened in Gujarat."),
            _hit("The board approved a dividend of eight rupees."),
        ]
        top = await LexicalReranker().rerank("what dividend was approved", chunks, top_k=2)
        assert "dividend" in top[0].text.lower()


class TestSynthesis:
    async def test_cited_answer_from_sources(self) -> None:
        llm = _answer("The final dividend approved was ₹8 per share [1].")
        chunks = [_hit("The board approved a final dividend of ₹8 per share.")]
        result = await synthesize_answer(llm, "m", "what dividend?", chunks)
        assert not result.refused
        assert "₹8" in result.answer
        assert result.citations == ["Reliance FY25 AGM"]

    async def test_refuses_when_no_chunks(self) -> None:
        # Out-of-corpus: refuse deterministically without calling the LLM.
        llm = FakeLLMProvider([])  # would raise if called
        result = await synthesize_answer(llm, "m", "unrelated question", [])
        assert result.refused
        assert result.citations == []

    async def test_refuses_below_relevance_floor(self) -> None:
        llm = FakeLLMProvider([])  # would raise if called
        weak = [_hit("irrelevant text", score=0.0)]
        result = await synthesize_answer(llm, "m", "question", weak)
        assert result.refused

    async def test_model_refusal_is_honored(self) -> None:
        llm = _answer("I don't have information about that in the filings I've ingested.")
        chunks = [_hit("some unrelated but retrieved text")]
        result = await synthesize_answer(llm, "m", "off-topic", chunks)
        assert result.refused
        assert result.citations == []
