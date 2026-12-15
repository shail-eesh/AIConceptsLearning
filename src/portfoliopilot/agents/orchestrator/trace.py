"""Trace steps — the teaching view of one chat turn.

CONCEPT: explainable AI pipeline / observability for humans
(see docs/concepts/explainable-demo-ui.md)

OTel spans (ADR-005) answer "what happened?" for an engineer in Jaeger. A `TraceStep` answers
the same question for a *learner* in the UI: which stage ran, which system it touched
(Postgres, pgvector, an LLM, an MCP server…), which AI concept it demonstrates, and a few
plain-language log lines. The orchestrator yields these as the turn progresses; the SSE
endpoint streams them; the UI lights up the matching node of the flow diagram.

Keeping this a small, typed vocabulary (not free text) is what lets the UI animate a diagram
from it, and lets tests assert "this question went through RAG" (trajectory evals).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Node(StrEnum):
    """Nodes of the flow diagram. One per pipeline stage the UI can light up."""

    GUARD_IN = "guard_in"
    ROUTER = "router"
    CACHE = "cache"
    PLANNER = "planner"  # the LLM choosing tools (live) or keyword rules choosing (offline)
    TOOLS = "tools"
    KB = "kb"
    RAG = "rag"
    NEWS = "news"
    RESEARCH = "research"
    CHAT = "chat"
    LLM = "llm"
    GUARD_OUT = "guard_out"
    MEMORY = "memory"


class Status(StrEnum):
    RUNNING = "running"
    DONE = "done"
    SKIPPED = "skipped"
    BLOCKED = "blocked"  # e.g. the guardrail stopped the turn
    HIT = "hit"  # cache hit
    ERROR = "error"


@dataclass(frozen=True)
class Concept:
    title: str
    doc: str  # file under docs/concepts/
    summary: str  # one plain-language sentence for the UI


# The AI/engineering concept each stage demonstrates, with its concept doc.
CONCEPTS: dict[str, Concept] = {
    "guardrails": Concept(
        "Guardrails",
        "guardrails-semantic-cache.md",
        "Deterministic checks run before and after the model, so safety never depends on "
        "the model behaving.",
    ),
    "advice_classifier": Concept(
        "Advice classifier (decision model)",
        "guardrails-semantic-cache.md",
        "A model that scores fixed options ('advice' / 'not advice') catches rephrasings the "
        "keyword rules miss; code compares its probability to a threshold.",
    ),
    "routing": Concept(
        "Routing and model tiering",
        "router-orchestrator.md",
        "Pick the cheapest path that can answer: exact facts, tools, documents, news, or a "
        "multi-step agent. Never 'RAG everything'.",
    ),
    "semantic_cache": Concept(
        "Semantic cache",
        "guardrails-semantic-cache.md",
        "If a very similar question was answered recently, reuse the answer instead of "
        "running the whole pipeline again.",
    ),
    "tool_calling": Concept(
        "Tool calling",
        "chat-tool-loop.md",
        "The LLM chooses which function to call; plain Python runs it. The LLM never does "
        "the maths.",
    ),
    "deterministic_pnl": Concept(
        "Deterministic P&L",
        "deterministic-pnl.md",
        "Money is computed with Decimal arithmetic in tested code, never by the model.",
    ),
    "tool_scopes": Concept(
        "Least-privilege tool scopes",
        "tool-registry-scopes.md",
        "Chat can only see read-only tools. Write tools (like orders) are invisible to it.",
    ),
    "kb_fact": Concept(
        "Tier-2 knowledge base",
        "fact-extraction-kb.md",
        "Exact facts (dates, dividends) are stored as structured rows and looked up by key: "
        "fast and hallucination-free.",
    ),
    "embeddings": Concept(
        "Embeddings",
        "embeddings-vectorstore.md",
        "Text is turned into a vector of numbers so 'similar meaning' becomes 'nearby vectors'.",
    ),
    "hybrid_search": Concept(
        "Hybrid search",
        "hybrid-retrieval-rerank.md",
        "Keyword search (BM25) and vector search run in parallel and are merged with "
        "Reciprocal Rank Fusion.",
    ),
    "rerank": Concept(
        "Reranking",
        "hybrid-retrieval-rerank.md",
        "A second, more careful scoring pass keeps only the best few passages for the model.",
    ),
    "contextual_retrieval": Concept(
        "Contextual retrieval",
        "contextual-retrieval.md",
        "Each chunk was stored with a short situating context, which makes it easier to find.",
    ),
    "grounded_answer": Concept(
        "Grounded answers with citations",
        "rag-synthesis-citations.md",
        "The model may only use the retrieved passages and must cite them, or refuse.",
    ),
    "mcp": Concept(
        "Model Context Protocol (MCP)",
        "mcp-servers.md",
        "A standard way to expose tools to AI apps. Our news server works in Claude Desktop too.",
    ),
    "agent_loop": Concept(
        "Bounded agent loop",
        "agent-runtime-adr008.md",
        "The model plans several steps itself, inside hard limits on steps, cost and time.",
    ),
    "prompt_versioning": Concept(
        "Versioned prompts",
        "prompt-versioning-caching.md",
        "Prompts live in files with versions, so every answer says which prompt produced it.",
    ),
    "memory": Concept(
        "Conversation memory",
        "sse-chat-ui.md",
        "Only the question and final answer are kept, so follow-up questions have context.",
    ),
    "provider_abstraction": Concept(
        "LLM provider abstraction",
        "llm-provider-abstraction.md",
        "All model calls go through one interface, so switching Gemini to Claude is config.",
    ),
}


@dataclass
class TraceStep:
    """One stage of a turn, as shown to the learner."""

    id: str
    node: Node
    title: str
    status: Status = Status.RUNNING
    system: str = ""  # what it touched: "Postgres", "pgvector", "Gemini (small model)"…
    model: str = ""  # the model that ran this step, if any (shown on the diagram box)
    concepts: list[str] = field(default_factory=list)  # keys into CONCEPTS
    logs: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)  # structured extras (e.g. chunk tables)
    duration_ms: int = 0
    _started: float = field(default_factory=time.perf_counter, repr=False)

    def log(self, line: str) -> TraceStep:
        self.logs.append(line)
        return self

    def finish(self, status: Status = Status.DONE) -> TraceStep:
        self.status = status
        self.duration_ms = round((time.perf_counter() - self._started) * 1000)
        return self

    def to_event(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "node": self.node.value,
            "title": self.title,
            "status": self.status.value,
            "system": self.system,
            "model": self.model,
            "concepts": [
                {
                    "key": k,
                    "title": CONCEPTS[k].title,
                    "doc": CONCEPTS[k].doc,
                    "summary": CONCEPTS[k].summary,
                }
                for k in self.concepts
                if k in CONCEPTS
            ],
            "logs": self.logs,
            "data": self.data,
            "duration_ms": self.duration_ms,
        }
