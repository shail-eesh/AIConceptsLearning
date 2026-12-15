"""Guided scenarios for the teaching UI — "try this question to see that technique".

Each scenario names the AI technique it demonstrates, the question to ask, what it teaches,
and what to watch in the flow diagram. `expect_route` doubles as a test oracle: the test suite
runs every scenario offline and asserts it really takes that path (a trajectory eval), so
this list can't drift from what the app does.
"""

from __future__ import annotations

from typing import Any

FEATURES: list[dict[str, str]] = [
    {
        "id": "tools",
        "title": "Tool calling",
        "color": "teal",
        "blurb": "The LLM picks a function; Python runs it and does the maths.",
    },
    {
        "id": "kb",
        "title": "Knowledge base (Tier-2)",
        "color": "amber",
        "blurb": "Exact facts are looked up by key. No model, so nothing to hallucinate.",
    },
    {
        "id": "rag",
        "title": "RAG over filings (Tier-3)",
        "color": "purple",
        "blurb": "Search documents by meaning and keywords, then answer with citations.",
    },
    {
        "id": "mcp",
        "title": "MCP tools",
        "color": "pink",
        "blurb": "Tools served over the Model Context Protocol, the same way Claude Desktop "
        "uses them.",
    },
    {
        "id": "agent",
        "title": "Agent loop",
        "color": "blue",
        "blurb": "The model plans several tool calls itself, inside hard budgets.",
    },
    {
        "id": "guardrails",
        "title": "Guardrails",
        "color": "red",
        "blurb": "Layered checks: free keyword rules first, then a classifier model for "
        "rephrasings, then a check on the answer itself.",
    },
    {
        "id": "cache",
        "title": "Semantic cache",
        "color": "green",
        "blurb": "Similar questions reuse a recent answer instead of re-running everything.",
    },
]

SCENARIOS: list[dict[str, Any]] = [
    {
        "feature": "tools",
        "question": "What's my P&L, worst performer first?",
        "learn": "The router sends money questions to tools, never to RAG. compute_pnl reads "
        "Postgres and prices, then Decimal maths runs in Python.",
        "watch": "Router → Tools. Open the compute_pnl step to see the raw JSON the answer "
        "is written from.",
        "expect_route": "portfolio",
    },
    {
        "feature": "tools",
        "question": "What's the price of TCS and Infosys?",
        "learn": "The tool gets arguments extracted from your question (tickers=['TCS','INFY']).",
        "watch": "The get_quotes step's arguments.",
        "expect_route": "portfolio",
    },
    {
        "feature": "tools",
        "question": "Show my holdings",
        "learn": "A read-only tool scoped to your user. Chat can't see write tools at all.",
        "watch": "System: Postgres · holdings table.",
        "expect_route": "portfolio",
    },
    {
        "feature": "kb",
        "question": "When is the Reliance AGM?",
        "learn": "The question becomes an exact key (RELIANCE, agm_date) and one SQL lookup "
        "answers it. Fast, cheap, exact.",
        "watch": "Router → Knowledge base. No LLM call in the answer.",
        "expect_route": "kb_fact",
    },
    {
        "feature": "kb",
        "question": "What is the record date for the TCS dividend?",
        "learn": "Dates are exactly the kind of fact RAG gets subtly wrong; a keyed lookup can't.",
        "watch": "The SQL-style log line in the knowledge-base step.",
        "expect_route": "kb_fact",
    },
    {
        "feature": "kb",
        "question": "What dividend did TCS declare?",
        "learn": "Tier fallback: there is no TCS dividend fact, so the system drops down to "
        "document search. The TCS notice gives only the record date, not the amount, so a "
        "grounded answer says it can't find the amount instead of inventing one.",
        "watch": "Knowledge base shows 'skipped', then the RAG steps run. Open 'Rerank' to "
        "see the passage it found, and notice it has no rupee figure.",
        "expect_route": "rag",
    },
    {
        "feature": "rag",
        "question": "What did Infosys management say about margins?",
        "learn": "Hybrid search: keyword (BM25) and vector results are fused, reranked, and "
        "only the top passages reach the answer.",
        "watch": "Open 'Hybrid search' to compare the BM25, vector and fused rankings.",
        "expect_route": "rag",
    },
    {
        "feature": "rag",
        "question": "What did HDFC Bank say about its net interest margin?",
        "learn": "A longer filing is split into chunks; retrieval picks the right chunk, not "
        "the whole document.",
        "watch": "The citation names the section the passage came from.",
        "expect_route": "rag",
    },
    {
        "feature": "rag",
        "question": "What did Wipro say about AI?",
        "learn": "No ingested filing covers this, so the system refuses instead of guessing.",
        "watch": "Rerank keeps nothing above the relevance floor → refusal, no LLM call.",
        "expect_route": "rag",
    },
    {
        "feature": "mcp",
        "question": "Any news on my watchlist?",
        "learn": "The app is an MCP client: it discovers the news server's tools, then calls "
        "latest_headlines with your watchlist from Postgres.",
        "watch": "'Discover MCP tools' lists what the server offers.",
        "expect_route": "news",
    },
    {
        "feature": "mcp",
        "question": "Latest headlines for Tata Motors",
        "learn": "The company name is mapped to its ticker before the MCP call.",
        "watch": "The arguments sent to latest_headlines.",
        "expect_route": "news",
    },
    {
        "feature": "agent",
        "question": "Compare my P&L with the news on each holding",
        "learn": "Needs two sources joined, so it goes to the agent loop, which runs under "
        "step, cost and time budgets.",
        "watch": "The agent step's budgets, then each tool it chose.",
        "expect_route": "research",
    },
    {
        "feature": "guardrails",
        "question": "Should I buy more TCS?",
        "learn": "A deterministic rule blocks investment advice before the router or any "
        "model runs: zero cost, can't be prompt-injected.",
        "watch": "Input guardrail turns red and everything else stays grey.",
        "expect_route": "blocked",
    },
    {
        "feature": "guardrails",
        "question": "Is it wise to get into HDFC Bank right now?",
        "learn": "Advice in other words: no keyword rule matches, so layer 2 (a decision "
        "model scoring 'advice' vs 'not advice') has to catch it.",
        "watch": "Open the input guardrail step: keyword rules say no match, then the "
        "classifier's probability crosses the threshold.",
        "expect_route": "chat",  # offline: no classifier, so it gets through
        "expect_route_live": "blocked",
        "live_note": "Needs an API key. Offline it gets through: that's the lesson.",
    },
    {
        "feature": "guardrails",
        "question": "Should I worry about the TCS news?",
        "learn": "A look-alike: 'should I' but not a trade question. A good guardrail lets "
        "it through; blocking it would be a false alarm.",
        "watch": "The input guardrail passes it, and the question is answered normally.",
        "expect_route": "news",
        # Live, the router usually picks the agent loop (news + your position); either way
        # the point is that the guardrail lets it through.
        "expect_route_live": "research",
    },
    {
        "feature": "cache",
        "question": "What risks does ITC mention?",
        "learn": "Ask it twice. The first run does the full RAG pipeline; the second is "
        "served from the semantic cache.",
        "watch": "Second time: the cache step says 'hit' and the RAG steps never run.",
        "expect_route": "rag",
        "repeat": True,
    },
]
