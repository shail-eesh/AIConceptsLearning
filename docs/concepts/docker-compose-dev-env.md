# Concept: Docker Compose dev environment

## What it is
A single declarative file (`docker-compose.yml`) that defines every backing service
the app needs — Postgres, Redis, and later Kafka/MinIO/Grafana — so the whole local
stack starts with one command: `docker compose up`.

## Where implemented
- `docker-compose.yml` — Phase 1 defines Postgres (pgvector image) + Redis, each with
  a healthcheck so migrations/app wait for readiness.

## How it works here
`docker compose up -d` pulls the pinned images and starts them with fixed ports and a
named volume (`pgdata`) so data survives restarts. The app connects using the URLs in
`.env` (which mirror the compose service settings). Healthchecks (`pg_isready`,
`redis-cli ping`) let dependent steps wait until a service actually accepts
connections, not just until the container exists.

Deliberate choice: we use the **`pgvector/pgvector:pg16`** image, not plain
`postgres:16`, from day one. Phase 1 doesn't use vectors, but Phase 2's RAG does —
starting on the vector-capable image means Tier-3 arrives as a `CREATE EXTENSION vector`
migration, with zero infrastructure change.

## Why this design
Master spec §2: *"a recruiter-engineer can run the whole system locally in 5 minutes."*
ADR-001's modular monolith is easiest to run when its dependencies are one command away.
Pinning image versions makes everyone's Postgres/Redis identical — the same
reproducibility goal as the uv lockfile, one layer down.

## Pros / Cons
- **Pros:** one-command onboarding; identical service versions everywhere; no polluting
  the host with local DB installs; trivially reset (`docker compose down -v`).
- **Cons:** requires Docker installed; compose is dev-only (production uses managed RDS/
  ElastiCache — documented as the scaling path, ADR-006); large images on first pull.

## Alternatives
- **Install Postgres/Redis natively on the host:** no Docker dependency, but version
  drift between developers and painful resets. *When:* a locked-down machine without
  Docker.
- **Testcontainers (spin services up per test run):** excellent for CI integration
  tests and used later for that; heavier than compose for day-to-day manual dev.
- **Dev Containers / full VM:** reproduces the *whole* toolchain, not just services;
  more overhead than needed here where uv already handles the Python side.

## Interview Q&A
- **Q:** Why pgvector's image before you need vectors? **A:** It costs nothing now and
  turns a disruptive Phase-2 infra swap into a one-line migration — cheap optionality.
- **Q:** How does this differ from production? **A:** Compose is dev-only; prod uses
  managed RDS + ElastiCache provisioned by Terraform. The compose file documents the
  service contract; IaC documents the deployment. Same versions, different lifecycle.
