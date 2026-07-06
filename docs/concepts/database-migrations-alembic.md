# Concept: Database migrations (Alembic)

## What it is
The database schema as **version-controlled, ordered scripts**. Each migration has an
`upgrade()` (apply a change) and `downgrade()` (reverse it) and a revision id linking it
to its parent, forming a chain. `alembic upgrade head` brings any database — a
teammate's laptop, CI, staging, prod — to the exact same schema. It's the Python
equivalent of EF Core Migrations / Flyway / Liquibase.

## Where implemented
- `alembic.ini` — tool config (script location, filename template). Deliberately has
  **no DB URL**; `env.py` supplies it.
- `migrations/env.py` — wires Alembic to our **async** engine and typed `Settings`;
  points `target_metadata` at the ORM `Base.metadata` for autogenerate.
- `migrations/versions/20260706_0001_initial_schema.py` — baseline schema (holdings,
  watchlists) + `CREATE EXTENSION vector`.
- Grep marker: `# CONCEPT: database-migrations-alembic`.

## How it works here
`env.py` reads `DATABASE_URL` from `config.get_settings()` (one source of truth, no
credentials in the committed ini), then runs migrations over an async connection via
`connection.run_sync(...)` — because our engine is async but Alembic's op API is sync.
`target_metadata = Base.metadata` lets `alembic revision --autogenerate` diff the ORM
models against the live DB to draft new migrations; we review and hand-edit every one.

The first migration is **hand-written** so it can (a) carry teaching notes and (b)
`CREATE EXTENSION IF NOT EXISTS vector` up front. That's the pgvector image choice paying
off: Phase 2's RAG needs only a migration that adds vector columns — no new
infrastructure. `downgrade()` drops the tables in reverse but intentionally leaves the
extension (dropping a shared extension can break unrelated objects; extensions are cheap).

## Why this design
ADR-006 (maintainability). Schema changes reviewed as code in PRs; every environment
converges to the same schema deterministically; no "run this SQL by hand in prod" step
that drifts environments apart. This is the DB-layer sibling of the uv lockfile and
pinned Docker images — reproducibility at every layer.

## Pros / Cons
- **Pros:** reproducible schema everywhere; reviewable history; forward+backward
  migrations; autogenerate speeds drafting; integrates with CI (`upgrade head` before
  tests).
- **Cons:** autogenerate is imperfect (misses some renames/constraints/`server_default`)
  — must be reviewed; long-lived branches can create migration-ordering conflicts;
  destructive migrations need care (backfill/one-way data changes).

## Alternatives
- **`Base.metadata.create_all()` (no migrations):** trivial for tests/prototypes, but no
  incremental evolution or history — can't alter a table in place on a populated prod DB.
  We use `create_all` only inside the integration-test fixture, never for real data.
- **Raw SQL scripts run by hand / Flyway-style plain SQL:** language-agnostic, but loses
  the Python model ↔ schema autogenerate loop. *When:* polyglot teams standardizing on
  SQL-first migrations.
- **ORM auto-sync (e.g. Django's makemigrations, or "just let the ORM create tables"):**
  Django's is comparable to Alembic; "let the ORM create tables" is the create_all
  anti-pattern for production.

## Interview Q&A
- **Q:** How do migrations work with an async SQLAlchemy engine? **A:** `env.py` opens an
  async connection and runs the sync migration ops through `connection.run_sync(...)`;
  the URL comes from typed Settings, not the ini.
- **Q:** Do you trust `--autogenerate`? **A:** As a first draft only. It diffs models vs
  DB but misses things like column renames and some constraints, so every generated
  script is reviewed and edited.
- **Q:** Why enable pgvector in the first migration before you use vectors? **A:** It
  makes Phase 2 a purely additive migration (vector columns) with zero infra change —
  cheap optionality, consistent with choosing the pgvector image early.
- **Q:** Why leave the extension in `downgrade()`? **A:** Extensions are shared and
  cheap; dropping one can cascade into unrelated objects. Downgrades reverse *this*
  migration's tables, not global state others may rely on.
