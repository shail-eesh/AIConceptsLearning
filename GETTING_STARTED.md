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
6. Loads sample company documents for Q&A (only if you've added an API key — see Step 5)

…and then starts the app. When you see `Uvicorn running on http://127.0.0.1:8000`, it's up.

It's safe to run again at any time. To stop the app press **Ctrl+C**.

---

## Step 4 — Try it (no API key needed)

| Open this | What you'll see |
|---|---|
| http://localhost:8000/docs | Interactive API explorer — click an endpoint → **Try it out** → **Execute** |
| `GET /v1/holdings` | The 12 synthetic holdings |
| `GET /v1/pnl` | Profit & loss per stock, computed by plain code (the AI never does maths) |
| `GET /v1/watchlists` | The demo watchlist |
| http://localhost:8000/health | `{"status":"ok"}` |

You don't need to log in — the app automatically uses a demo sandbox user.

Run the test suite (all offline, ~1 minute):
```bash
uv run pytest
```

---

## Step 5 — Turn on the AI features (free Gemini key)

The **chat assistant** (http://localhost:8000/), **voice**, and **document Q&A**
(`GET /v1/ask?q=...`) need a large language model. The project uses Google Gemini's
**free tier**:

1. Go to https://aistudio.google.com → **Get API key** → create a key.
2. Open the `.env` file in the project folder and paste it after the `=`:
   ```
   GOOGLE_API_KEY=your-key-here
   ```
3. Stop the app (Ctrl+C) and run the setup script again. This time step 6 loads the
   sample documents, and the app restarts with AI enabled.

Now try in the chat page:
- *"What's my P&L, worst performer first?"* — watch the tool-call chip appear, then the answer
- *"and the best one?"* — follow-up memory
- *"Should I buy more TCS?"* — politely refuses (no investment advice, by design)
- The 🎤 button for voice (Chrome/Edge)

And document Q&A with citations:
http://localhost:8000/v1/ask?q=What%20did%20TCS%20say%20at%20its%20AGM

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
