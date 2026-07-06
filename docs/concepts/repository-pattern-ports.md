# Concept: Repository pattern & ports as Protocols (+ fakes vs mocks)

## What it is
The **repository pattern** hides data storage behind a collection-like interface: the
rest of the app says "add this holding" / "list holdings" and never sees SQL. Here the
interface is a **port** — a `typing.Protocol` declared in the pure domain — and the
Postgres code is an **adapter** that satisfies it. A second adapter, an **in-memory
fake**, satisfies the same port for fast tests.

## Where implemented
- Ports: `src/portfoliopilot/domain/ports.py` — `PortfolioRepository`,
  `WatchlistRepository` (async `Protocol`s).
- Real adapter: `src/portfoliopilot/adapters/db/repository.py` (+ `orm.py`, `engine.py`).
- Fake adapter: `src/portfoliopilot/adapters/inmemory.py`.
- Tests: `tests/adapters/test_inmemory_repository.py` (fake, unit) and
  `tests/adapters/test_db_repository_integration.py` (real Postgres, self-skipping).
- Grep marker: `# CONCEPT: repository-pattern-ports`.

## How it works here
The domain defines what it needs as `async` Protocol methods over domain models
(`Holding`, `Watchlist`). Two adapters implement them **structurally** — neither
inherits from the Protocol; mypy verifies the method shapes match. The SQL adapter maps
`HoldingRow` ↔ `Holding` in one place (`_to_holding` / `_to_watchlist`), so ORM rows
never leak into the domain and domain models never leak into the DB layer. Every
operation is scoped by `owner`, mirroring the DB's `(owner, name)` uniqueness — ready
for real per-user auth (Week C) with no signature change.

**Fakes vs mocks.** The in-memory repo is a *fake*: a real, working implementation
backed by a dict (it assigns ids, enforces ownership, upserts). Tests assert
*behavior* ("add then list returns it"), which stays valid as the code evolves. A
*mock* would instead assert "`.execute()` was called with this SQL" — testing
interactions that break on any refactor and prove nothing about correctness. We keep a
handful of real-Postgres integration tests to catch what a fake can't (column types,
constraints, array round-trips); those give us the confidence to use the fake everywhere
else — and it doubles as an offline demo mode.

## Why this design
ADR-001 (modular monolith with enforced boundaries) + ADR-006 (swap the DB by writing
one adapter). The port is the extraction seam: if the portfolio module ever becomes its
own service, its port already defines the contract. Keeping ORM rows separate from
domain models avoids the "anemic domain / active-record" coupling where a schema change
ripples into business logic.

## Pros / Cons
- **Pros:** domain testable with zero I/O; DB swappable; SQL localized; boundary
  enforced by mypy (Protocols) + import-linter; fakes give fast, behavior-level tests.
- **Cons:** mapping code is boilerplate (row ↔ model by hand); two implementations to
  keep in sync (the integration tests are the safety net); Protocols catch shape
  mismatches only when something is typed against the port.

## Alternatives
- **Use the ORM session directly in services/routes:** less code now, but couples
  business logic to SQLAlchemy and makes unit tests need a database. *When:* a small
  CRUD app with no swap/testability goals.
- **Active Record (model = row = domain object):** very productive (Django-style), but
  the domain inherits persistence concerns and mutability. *When:* CRUD-heavy apps where
  that coupling is acceptable.
- **`abc.ABC` base classes instead of Protocols:** requires adapters to inherit,
  re-coupling them to the domain. Protocols give the same static safety with looser
  coupling. *When:* you want to share default method implementations.
- **Mocks instead of a fake:** fine for asserting a specific interaction (e.g. "we did
  call the payment gateway"), but a poor default — brittle and behavior-blind.

## Interview Q&A
- **Q:** Protocol vs ABC for the port? **A:** Protocol = structural typing: adapters
  conform by shape, not inheritance, so they stay decoupled from the domain; mypy still
  enforces the contract statically.
- **Q:** Why map ORM rows to separate domain models instead of using the ORM object?
  **A:** To keep the domain pure and immutable and insulate business rules from schema
  changes — the classic argument against an anemic/active-record domain.
- **Q:** Fake or mock — which and why? **A:** A fake by default: it lets me test
  behavior, which survives refactors; I reserve mocks for verifying a specific
  side-effecting interaction. A few real-Postgres integration tests back the fake.
- **Q:** How do you keep the fake honest? **A:** Both implement the same port and pass
  the same behavioral expectations; integration tests run the SQL adapter against real
  Postgres so divergences (types, constraints) surface.
