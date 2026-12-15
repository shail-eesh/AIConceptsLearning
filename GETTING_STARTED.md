# Getting Started — run PortfolioPilot on your own machine

This guide assumes nothing except a laptop (macOS, Linux or Windows) and about 10 minutes.
You do **not** need Python installed, a database, or an API key for the first run.

---

## Step 1 — Install two tools (one-time)

| Tool | What it's for | Install |
|---|---|---|
| **Docker Desktop** | Runs the database (Postgres) and cache (Redis) for you | https://www.docker.com/products/docker-desktop/ |
| **uv** | Installs Python 3.12 and all Python packages for you | see below |

Install **uv**:

- macOS / Linux:
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
- Windows (PowerShell):
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

Then **close and reopen your terminal**, and **start Docker Desktop** (wait until it says
"running").

Check both work:
```bash
docker info
```
```bash
uv --version
```

---

## Step 2 — Get the code

Clone the repo (or unzip the folder you were given) and open a terminal inside it:
```bash
cd AIConceptsLearning
```

---

## Step 3 — Run the one-command setup

- macOS / Linux:
  ```bash
  ./scripts/setup.sh
  ```
- Windows (PowerShell):
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
  ```

That script does everything, in order, and tells you which step it's on:

1. Checks Docker and uv are installed and Docker is running
2. Creates your config file `.env` from `.env.example` (offline demo mode)
3. Starts Postgres + Redis in Docker
4. Installs Python 3.12 and every dependency into a local `.venv`
5. Creates the database tables and loads a synthetic demo portfolio (12 Indian stocks)
6. Loads sample company filings for Q&A (chunked, embedded and indexed) plus a small fact table

…and then starts the app. When you see `Uvicorn running on http://127.0.0.1:8000`, it's up.

It's safe to run again at any time. To stop the app press **Ctrl+C**.

---

## Step 4 — Try it (no API key needed)

Open **http://localhost:8000/**. It's a teaching app with three columns:

1. **Try a scenario** (left): each question demonstrates one AI technique (tool calling,
   knowledge-base lookup, RAG over filings, MCP tools, an agent loop, guardrails, the
   semantic cache). Below them you can browse the data behind the app: the portfolio, the
   watchlist, the ingested documents, the fact table and the tools.
2. **Chat** (middle): the answer, with which path it took, how many LLM calls and the cost.
3. **Behind the scenes** (right): a flow diagram lights up each stage as it runs, and a log
   explains every step in plain words (which system was touched and why). Open a step to
   see its data, e.g. the keyword vs vector vs fused rankings for RAG. Click any blue
   concept tag to read how that technique works and where it lives in the code.

Without an API key the app runs in **offline mode**: each step that would call an LLM is
replaced by a clearly labelled stand-in (keyword router, templates, quoted passages
instead of a written answer). Everything else (Postgres, vector search, the reranker, MCP,
the cache) runs for real.

Prefer raw APIs? http://localhost:8000/docs has an interactive API explorer
(`GET /v1/holdings`, `GET /v1/pnl`, `GET /v1/watchlists`). You don't need to log in: the
app uses a demo sandbox user.

Run the test suite (all offline, ~1 minute):
```bash
uv run pytest
```

---

## Step 5 — Turn on the LLM steps (free Gemini key)

With a key, the stand-ins are replaced by real model calls: a small model routes
questions, a large model writes answers from tool results and cited passages, and
ingestion adds LLM fact extraction and contextual retrieval. The trace panel then also
shows each LLM call's model, tokens and cost.

1. Go to https://aistudio.google.com → **Get API key** → create a key.
2. Open the `.env` file in the project folder and paste it after the `=`:
   ```
   GOOGLE_API_KEY=your-key-here
   ```
3. Stop the app (Ctrl+C) and run the setup script again. Ingestion re-runs with the LLM
   steps, and the app restarts in live mode (the header badge says so).

Then re-run the same scenarios and compare the trace with the offline one. Also try a
follow-up such as *"and the best one?"* (conversation memory) and the 🎤 button for voice
(Chrome/Edge).

> Never commit your `.env` — it's already in `.gitignore`.

---

## Optional extras

| Want to… | Run |
|---|---|
| Use live (delayed) stock prices instead of fake ones | set `USE_FAKE_QUOTES=false` in `.env`, restart |
| See tracing in Jaeger | `docker compose --profile obs up -d`, set `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318` in `.env`, restart, open http://localhost:16686 |
| Start the Kafka event backbone | `docker compose --profile events up -d` |
| Run the AI quality evals (needs key) | `uv run python -m evals.run` |
| Use the MCP servers in Claude Desktop | see [`mcp_servers/README.md`](mcp_servers/README.md) |
| Follow a guided 3-minute demo | see [`docs/demo-script.md`](docs/demo-script.md) |

---

## Everyday commands

```bash
docker compose up -d                                       # start database + cache
```
```bash
uv run uvicorn portfoliopilot.api.app:app --port 8000      # start the app
```
```bash
docker compose down                                        # stop database + cache (data is kept)
```
```bash
docker compose down -v                                     # wipe the database completely (re-run setup after)
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Docker is installed but not running` | Open Docker Desktop and wait for it to finish starting |
| `uv: command not found` | Close and reopen the terminal after installing uv |
| `port is already allocated` (5433 / 6380) | Something else uses that port; stop it, or change the left-hand port in `docker-compose.yml` **and** in `.env` |
| `address already in use` on 8000 | Another app is on 8000 — use `--port 8001` and open http://localhost:8001 |
| Chat says nothing / `Missing Gemini API key` in the terminal | Add `GOOGLE_API_KEY` to `.env` (Step 5) and restart |
| `/v1/ask` returns *Internal Server Error* | Same — needs the key, and re-run setup so documents get loaded |
| Changed `USE_FAKE_EMBEDDINGS` and Q&A got worse | Re-run ingestion: `uv run python -m portfoliopilot.agents.ingestion.run data/corpus/synthetic.json` |
| Windows: *running scripts is disabled* | Use the exact command in Step 3 (it includes `-ExecutionPolicy Bypass`) |
| Anything else | `docker compose down -v`, then run the setup script again for a clean slate |

---

**What's what:** this is a learning project — every design decision is explained in
[`docs/concepts/INDEX.md`](docs/concepts/INDEX.md) and [`docs/adr/`](docs/adr/). All data is
synthetic and nothing here is investment advice.
