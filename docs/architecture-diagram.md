# Architecture diagram

The full system across all five phases. Everything behind ports/adapters (hexagonal); the LLM
never computes numbers; queries are routed to the cheapest capable path.

```mermaid
flowchart TD
    subgraph Browser
      UI["Chat UI (HTMX + SSE + Web Speech)"]
    end
    UI -->|SSE| API["FastAPI gateway<br/>(OIDC-JWT, rate limit, OTel)"]

    API --> ROUTER["Router agent (small model)<br/>route by data shape"]
    ROUTER -->|numbers| T1["Tier-1: deterministic tools<br/>holdings · quotes · P&L"]
    ROUTER -->|exact facts| T2["Tier-2: knowledge base<br/>AGM/dividend facts (keyed)"]
    ROUTER -->|discussion| T3["Tier-3: contextual RAG<br/>hybrid search + rerank + cite"]
    ROUTER -->|news| MCP["MCP news / market-data servers"]
    ROUTER -->|multi-step| AGENT["Research agent<br/>(ADR-008 runtime: budgets, taxonomy)"]

    T1 --> DOMAIN["Domain core (pure)<br/>models · pnl · guardrails"]
    T2 --> PG[("Postgres + pgvector")]
    T3 --> PG
    T1 --> PG

    subgraph Async["Event-driven (Kafka/Redpanda)"]
      ING["Ingestion pipeline<br/>parse → facts + contextual chunks → embed"]
      NEWS["News-watcher (workflow)<br/>pull → classify → alerts"]
      DOTNET[".NET Semantic Kernel<br/>corporate-actions watcher"]
    end
    ING --> PG
    NEWS -->|alerts topic| API
    DOTNET -->|shared topics + OTel| PG

    API --> LLM["LLMProvider port → LiteLLM<br/>(Gemini default; cost logged; OTel span)"]
    ROUTER --> LLM
    T3 --> LLM
    AGENT --> LLM

    API --> CACHE[("Redis: sessions · semantic cache · rate limit")]
    API --> OTEL["OTel → Jaeger/Tempo · Langfuse · SLO dashboard"]
```

## Legend of the hard rules visible here
- **LLM never computes numbers** — Tier-1 tools call the pure domain (`pnl.py`).
- **Route by data shape** — the router picks Tier-1/2/3/MCP/agent, never "RAG everything".
- **Bounded agents** — the research agent runs the ADR-008 runtime (four budgets, taxonomy).
- **Everything instrumented** — every LLM call is a cost-logged OTel span (cross-language).
