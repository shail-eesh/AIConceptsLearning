# Concept: FastAPI dependency injection, API versioning & DTOs

## What it is
Three related API-layer ideas:

- **Dependency injection (DI)** — routers declare what they need (a repository, a quote
  provider, the current owner) as `Depends(...)` parameters; FastAPI resolves and injects
  them. Providers are the single place concrete adapters are chosen.
- **API versioning** — all endpoints live under `/v1`, so we can ship a `/v2` with
  breaking changes without breaking existing clients.
- **DTOs vs domain models** — request bodies use dedicated schemas (`HoldingCreate`), not
  the domain models, so the wire contract and the internal model can evolve independently.

## Where implemented
- Providers / composition root: `src/portfoliopilot/api/dependencies.py`,
  `src/portfoliopilot/api/app.py` (`create_app` + lifespan).
- Routers: `src/portfoliopilot/api/routers/{portfolio,watchlist,pnl}.py` (all `/v1/...`).
- DTOs: `src/portfoliopilot/api/schemas.py`.
- Tests: `tests/api/test_api.py` — full HTTP stack with fakes injected via
  `app.dependency_overrides`.
- Grep marker: `# CONCEPT: fastapi-di-versioning`.

## How it works here
Routers depend on **ports** (`PortfolioRepository`, `QuoteProvider`), never concrete
classes. `dependencies.py` maps each port to its default adapter; `get_session` yields a
request-scoped SQLAlchemy session (commit on success, rollback on error — a unit of work
per request). `create_app()` is the composition root: it builds the engine/session
factory once in the lifespan handler, stores them on `app.state`, and mounts the routers.

Because routers depend on providers, tests swap the whole persistence + market-data layer
for in-memory fakes with three `app.dependency_overrides` lines — exercising routing,
validation, serialization, and DI end-to-end with **no Postgres and no network**. The DB
adapter's own SQL is covered separately by the repo integration tests.

DTOs reuse the domain's constrained types (`Ticker`, `Price`), so a bad payload is
rejected with a `422` at the boundary. Money (`Decimal`) serializes to a JSON **string** —
precise on the wire, no float rounding.

(One tooling note: FastAPI's DI requires calling `Depends()` in argument defaults, which
trips lint rule B008; we mark those calls immutable in ruff config rather than fight the
idiom.)

## Why this design
ADR-001 (module boundaries) + ADR-006 (swap adapters freely). DI makes the composition
root explicit and testable; versioning is the REST sibling of Kafka schema evolution
(both let contracts change without breaking consumers); separating DTOs from domain models
keeps the public API stable as the domain grows.

## Pros / Cons
- **Pros:** trivial to test (override providers with fakes); adapters swappable in one
  place; clean OpenAPI generated automatically; per-request unit of work; validation at
  the edge.
- **Cons:** DI indirection to trace ("where does this repo come from?"); DTO/domain split
  is extra mapping code; version proliferation if not disciplined.

## Alternatives
- **Instantiate adapters directly inside routes:** less indirection, but couples routes to
  concrete classes and makes tests need real infra. Rejected.
- **A third-party DI container (e.g. `dependency-injector`):** more powerful for large
  graphs, but FastAPI's built-in `Depends` is enough here and one less dependency.
- **No versioning / header-based versioning:** URL `/v1` is the simplest, most visible
  scheme; header versioning is cleaner for some but harder to explore/curl.
- **Expose domain models directly as request bodies:** fewer classes, but every domain
  change becomes a breaking API change. We split them deliberately.

## Interview Q&A
- **Q:** How do you test the API without a database? **A:** Routers depend on ports via
  providers; tests override those providers with in-memory fakes through
  `app.dependency_overrides`, so the full HTTP stack runs deterministically with no infra.
- **Q:** Where are concrete adapters chosen? **A:** Only in `dependencies.py` /
  `create_app()` — the composition root. Routers know only the ports.
- **Q:** Why separate DTOs from domain models? **A:** To decouple the wire contract from
  internal representation, so the domain can evolve without breaking clients (and vice
  versa), and to avoid leaking internal fields.
- **Q:** How is money represented over the wire? **A:** As a JSON string from `Decimal`,
  so precision is preserved — consistent with never using float for money anywhere.
