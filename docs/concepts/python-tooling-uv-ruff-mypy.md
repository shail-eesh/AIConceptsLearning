# Concept: Python tooling — uv, ruff, mypy

## What it is
The modern Python developer toolchain, chosen to give a .NET architect the same
guarantees they're used to (fast reproducible builds, one config, a compiler-like
type check, an opinionated formatter):

- **uv** — an extremely fast package/venv/lockfile manager (Rust). Replaces
  pip + virtualenv + pip-tools + poetry. Produces a locked, reproducible env.
- **ruff** — a Rust-speed linter *and* formatter. Replaces flake8 + isort + black +
  pyupgrade + many plugins with one tool.
- **mypy** — a static type checker. In `strict` mode it's the closest Python has to
  the C# compiler catching type errors before runtime.

## Where implemented
- `pyproject.toml` — all three configured in one file (`[tool.ruff]`, `[tool.mypy]`,
  dependencies + `uv.lock` for uv).
- `.github/workflows/ci.yml` (Week C) — runs `ruff → mypy → pytest → evals` as gates.

## How it works here
`pyproject.toml` is the single source of truth (PEP 621). `uv sync --extra dev` reads
it, resolves the full graph, and writes `uv.lock` (a hash-pinned lockfile — the
`packages.lock.json` equivalent) so every machine and CI runner gets byte-identical
dependencies. ruff lints with a strict-but-pragmatic rule set (pyflakes, pycodestyle,
isort, bugbear, annotations…) and formats. mypy runs `strict = true` with the Pydantic
plugin so model types are understood. All three are cheap enough to run on every save
and in pre-commit.

## Why this design
ADR-006 (maintainability). A learning project lives or dies on fast feedback loops:
uv makes "clone → running in 30s" real; ruff/mypy catch whole classes of bugs before
tests even run, which matters more in a dynamically-typed language than a statically-
typed one. One config file keeps the "how do I build this?" answer trivial.

## Pros / Cons
- **Pros:** blazing fast (uv/ruff are seconds, not minutes); one config; strict typing
  recovers much of the safety net a .NET dev expects; reproducible via lockfile.
- **Cons:** uv is young (fast-moving; pin the version); `mypy --strict` on a Python
  codebase means real annotation effort (accepted deliberately — it's a learning goal);
  ruff occasionally lags a brand-new lint that a niche plugin already has.

## Alternatives
- **pip + venv + requirements.txt:** universal, but no real lockfile by default, slow,
  and you assemble the linter/formatter/typer yourself. *When you'd use it:* tiny
  scripts or environments where you can't install uv.
- **Poetry:** mature, good UX, but slower than uv and heavier. *When:* teams already
  standardized on it.
- **black + isort + flake8 (separate tools):** the pre-ruff standard; more moving parts
  and slower. ruff is a drop-in superset.
- **pyright instead of mypy:** faster, great in-editor (VS Code/Pylance), but mypy is the
  reference implementation and integrates cleanly in CI. Either is defensible.

## Interview Q&A
- **Q:** How do you get reproducible builds in Python? **A:** `uv.lock` hash-pins the
  entire resolved graph; `uv sync` reproduces it exactly, and CI installs from the same
  lock — no "works on my machine" drift.
- **Q:** Dynamic language — how do you keep it safe at scale? **A:** `mypy --strict`
  plus ruff's annotation rules make missing/loose types a build failure; combined with
  Pydantic validation at the boundaries, most type errors surface before runtime.
- **Q:** Why one tool (ruff) for lint + format? **A:** Fewer moving parts, one config,
  and it's fast enough to run on every keystroke — so the standard is actually followed.
