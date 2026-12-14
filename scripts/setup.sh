#!/usr/bin/env bash
# One-command local setup for PortfolioPilot (macOS / Linux).
# Usage:  ./scripts/setup.sh          (setup + start the app)
#         ./scripts/setup.sh --no-run (setup only)
# Safe to re-run: every step is idempotent.
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n\033[1;36m==> %s\033[0m\n' "$1"; }
fail() { printf '\n\033[1;31mERROR: %s\033[0m\n' "$1"; exit 1; }

step "1/6 Checking prerequisites"
command -v docker >/dev/null || fail "Docker not found. Install Docker Desktop: https://www.docker.com/products/docker-desktop/"
docker info >/dev/null 2>&1 || fail "Docker is installed but not running. Open Docker Desktop, wait for it to start, then re-run."
command -v uv >/dev/null || fail "uv not found. Install it with:  curl -LsSf https://astral.sh/uv/install.sh | sh   (then open a new terminal)"
echo "docker + uv OK"

step "2/6 Creating .env (config)"
if [ -f .env ]; then echo ".env already exists - keeping it"; else cp .env.example .env; echo "created .env from .env.example (offline demo mode)"; fi

step "3/6 Starting Postgres + Redis in Docker"
docker compose up -d --wait

step "4/6 Installing Python dependencies (uv downloads Python 3.12 if needed)"
uv sync --extra dev

step "5/6 Creating database tables + demo portfolio"
uv run alembic upgrade head
uv run python -m portfoliopilot.adapters.db.seed

step "6/6 Loading the sample documents for Q&A (RAG)"
if grep -Eq '^GOOGLE_API_KEY=.+' .env; then
  uv run python -m portfoliopilot.agents.ingestion.run data/corpus/synthetic.json
else
  echo "Skipped: no GOOGLE_API_KEY in .env (document Q&A and chat need one)."
  echo "Add the key later, then run:  uv run python -m portfoliopilot.agents.ingestion.run data/corpus/synthetic.json"
fi

if [ "${1:-}" = "--no-run" ]; then
  printf '\nSetup done. Start the app with:\n  uv run uvicorn portfoliopilot.api.app:app --port 8000\n'
  exit 0
fi

step "Starting the app -> open http://localhost:8000  (Ctrl+C to stop)"
exec uv run uvicorn portfoliopilot.api.app:app --port 8000
