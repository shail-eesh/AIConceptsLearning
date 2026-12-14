# One-command local setup for PortfolioPilot (Windows PowerShell).
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#         add -NoRun to set up without starting the app. Safe to re-run.
param([switch]$NoRun)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host "`nERROR: $m" -ForegroundColor Red; exit 1 }
function Run($exe, [string[]]$argv) { & $exe @argv; if ($LASTEXITCODE -ne 0) { Fail "'$exe $argv' failed" } }

Step "1/6 Checking prerequisites"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Fail "Docker not found. Install Docker Desktop: https://www.docker.com/products/docker-desktop/" }
docker info *> $null; if ($LASTEXITCODE -ne 0) { Fail "Docker is installed but not running. Start Docker Desktop, then re-run." }
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Fail "uv not found. Install:  powershell -ExecutionPolicy ByPass -c `"irm https://astral.sh/uv/install.ps1 | iex`"  (then open a new terminal)" }
Write-Host "docker + uv OK"

Step "2/6 Creating .env (config)"
if (Test-Path .env) { Write-Host ".env already exists - keeping it" } else { Copy-Item .env.example .env; Write-Host "created .env (offline demo mode)" }

Step "3/6 Starting Postgres + Redis in Docker"
Run docker @("compose", "up", "-d", "--wait")

Step "4/6 Installing Python dependencies"
Run uv @("sync", "--extra", "dev")

Step "5/6 Creating database tables + demo portfolio"
Run uv @("run", "alembic", "upgrade", "head")
Run uv @("run", "python", "-m", "portfoliopilot.adapters.db.seed")

Step "6/6 Loading the sample documents for Q&A (RAG)"
if (Select-String -Path .env -Pattern '^GOOGLE_API_KEY=.+' -Quiet) {
  Run uv @("run", "python", "-m", "portfoliopilot.agents.ingestion.run", "data/corpus/synthetic.json")
} else {
  Write-Host "Skipped: no GOOGLE_API_KEY in .env (document Q&A and chat need one)."
  Write-Host "Add the key later, then run:  uv run python -m portfoliopilot.agents.ingestion.run data/corpus/synthetic.json"
}

if ($NoRun) { Write-Host "`nSetup done. Start with:  uv run uvicorn portfoliopilot.api.app:app --port 8000"; exit 0 }
Step "Starting the app -> open http://localhost:8000  (Ctrl+C to stop)"
& uv run uvicorn portfoliopilot.api.app:app --port 8000
