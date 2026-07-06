# Production image for the API (F10). uv-based, slim, non-root.
FROM python:3.12-slim

# uv: fast, reproducible installs from the lockfile.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Install deps first (cached layer) using the lockfile for reproducibility.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy the app + prompts, then install the project itself.
COPY src ./src
COPY prompts ./prompts
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --frozen --no-dev

# Run as a non-root user (security hygiene).
RUN useradd -m appuser
USER appuser

EXPOSE 8000
# Serve. Migrations run as a separate one-off task/step, not at container start.
CMD ["uv", "run", "uvicorn", "portfoliopilot.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
