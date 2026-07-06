# Demo script — Phase 1 (F1 + F2)

A 3-minute walkthrough that shows the architecture, not just the feature.

## Setup (once)
```bash
docker compose up -d
uv sync --extra dev
cp .env.example .env      # set USE_FAKE_QUOTES=true for offline; GOOGLE_API_KEY for live chat
uv run alembic upgrade head
uv run python -m portfoliopilot.adapters.db.seed
uv run uvicorn portfoliopilot.api.app:app --port 8000
```

## The walkthrough
1. **The portfolio API** — open `http://localhost:8000/docs`.
   - `GET /v1/holdings` → the seeded synthetic portfolio (12 NSE holdings).
   - `GET /v1/pnl` → deterministic P&L. **Talking point:** every number here comes from
     `domain/pnl.py` (pure, property-tested) — the LLM never does arithmetic (hard rule #1).

2. **The chat assistant** — open `http://localhost:8000/`.
   - Ask: *"What's my P&L, worst performer first?"*
   - **Watch the reasoning stream**: a 🔧 `compute_pnl` chip appears (SSE), then the answer.
     **Talking point:** the model chose the tool and phrased the answer; the tool computed
     the number. Tool calls are least-privilege scoped — chat physically can't call
     write/admin tools (ADR-004).
   - Ask: *"Should I buy more TCS?"* → it declines. **Talking point:** advice-refusal guardrail.
   - Ask a follow-up (*"and the best one?"*) → multi-turn memory works.

3. **The engineering underneath** (open the repo)
   - `docs/concepts/INDEX.md` — the concept map; open any doc to show why/pros/cons.
   - Bounded loop + error-as-observation repair (`agents/chat/engine.py`).
   - Cost/tokens logged per LLM call; OTel spans (`llm.complete`) — set
     `OTEL_EXPORTER_OTLP_ENDPOINT` and `docker compose --profile obs up` to see traces in
     Jaeger (`http://localhost:16686`).
   - Eval-gated CI: `evals/golden/f1_f2.json` + `uv run python -m evals.run`.

## One-liner talking points
- "The LLM never computes numbers — deterministic, property-tested P&L."
- "Agents are bounded loops with a failure taxonomy, not `while True` + `try/except`."
- "Provider-agnostic via a port — runs on Gemini's free tier; Anthropic is a two-line swap."
- "I can show you accuracy, cost, and latency per feature — observability is built in."
