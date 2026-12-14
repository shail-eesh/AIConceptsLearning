# PortfolioPilot — AI Portfolio Assistant (learning project, enterprise-grade)

Voice-enabled AI assistant for Indian retail investors: portfolio P&L via tool calling, autonomous news/corporate-action watch agents on Kafka, and cited answers from real AGM filings via contextual RAG. Built in public by a 20-yr .NET/fintech architect learning GenAI engineering — every architectural decision documented with pros/cons.

> ⚠️ Demo system: synthetic portfolio, free delayed data, **no investment advice** (guardrail-enforced).

## Documentation map
| Doc | Purpose |
|---|---|
| `PortfolioPilot_Project_Spec.md` | Master spec: features F1–F10, ADR summaries, stack, build order |
| `docs/PRD.md` | Product requirements |
| `docs/ARD.md` | Architecture reference (components, flows, quality attributes) |
| `docs/adr/` | Architecture Decision Records 001–008 |
| `docs/BACKLOG.md` | Phase plan & current tasks |
| `CLAUDE.md` | Working agreement & hard rules for AI-assisted development |
| `Month1_Study_Plan.md` / `AI_Career_Roadmap_Shailesh.md` | Learning plan behind the project |

## Highlights (what this project demonstrates)
- Three-tier retrieval: deterministic tools / curated knowledge base / RAG — right tool per data shape (ADR-002)
- Anthropic Contextual Retrieval with measured before/after recall (ADR-007)
- Agents as bounded state machines with a tool-failure taxonomy — not while-loops (ADR-008)
- Own open-source MCP servers (news, market data) installable in Claude Desktop (F4)
- Event-driven autonomous agents on Kafka, incl. a .NET 8 + Semantic Kernel service with cross-language tracing (F5)
- Eval-gated CI, versioned prompts, public quality/cost dashboards (ADR-005/006)
- Security mapped to OWASP Top 10 for LLM Applications (ADR-004)

## Status
**All 5 phases implemented** (F1–F10). Portfolio + tool-calling chat; Tier-2 KB + Tier-3
contextual RAG; MCP servers + Kafka agents + .NET/Semantic-Kernel scaffold; router + true
agent loop + guardrails/cache/SLOs; voice + Terraform/Docker. 140 tests green; every concept
documented in [`docs/concepts/`](docs/concepts/INDEX.md). Architecture:
[`docs/architecture-diagram.md`](docs/architecture-diagram.md).

Remaining external steps (need your accounts/keys): live AWS `terraform apply`, a Gemini key
for live chat, and building the .NET service (needs the .NET 8 SDK). See `docs/BACKLOG.md`.

## Getting started
**New here? Follow [GETTING_STARTED.md](GETTING_STARTED.md)** — install Docker + uv, then one
command (`./scripts/setup.sh`, or `scripts\setup.ps1` on Windows) does the rest. No API key
needed for the first run.

Manual steps, for reference. Prerequisites: [uv](https://docs.astral.sh/uv/), Docker.

```bash
# 1. Backing services (Postgres+pgvector on :5433, Redis on :6380)
docker compose up -d

# 2. Install deps + create the venv
uv sync --extra dev

# 3. Config: copy the template and (optionally) add a Gemini key for live chat
cp .env.example .env
#    The template starts in offline mode (USE_FAKE_QUOTES / USE_FAKE_EMBEDDINGS = true)
#    For live chat + document Q&A, set GOOGLE_API_KEY (free: https://aistudio.google.com)

# 4. Database: migrate + seed the synthetic demo portfolio
uv run alembic upgrade head
uv run python -m portfoliopilot.adapters.db.seed
#    (with GOOGLE_API_KEY set) load the sample documents for document Q&A
uv run python -m portfoliopilot.agents.ingestion.run data/corpus/synthetic.json

# 5. Run the app
uv run uvicorn portfoliopilot.api.app:app --port 8000
#    Chat UI:  http://localhost:8000/      REST/OpenAPI: http://localhost:8000/docs
```

Quality gates (what CI runs): `uv run ruff check src tests evals && uv run mypy &&
uv run lint-imports && uv run pytest`.

## Learning documentation
Every technical concept is documented in [`docs/concepts/`](docs/concepts/INDEX.md) —
what it is, where/how it's implemented, why this design, pros/cons, alternatives, and
interview Q&A. Start at the [concept index](docs/concepts/INDEX.md). Deploy checklist:
[`docs/deploy/phase1-aws.md`](docs/deploy/phase1-aws.md). Demo script:
[`docs/demo-script.md`](docs/demo-script.md).
