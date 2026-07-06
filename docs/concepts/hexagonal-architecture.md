# Concept: Hexagonal architecture (ports & adapters)

## What it is
A way of structuring an application so the **business logic sits in a pure core**
that knows nothing about the outside world (databases, web frameworks, LLM vendors).
The core declares *ports* — interfaces describing what it needs ("something that can
fetch a quote", "something that can generate text"). The outside world provides
*adapters* — concrete implementations of those ports (yfinance, Postgres, LiteLLM).
Dependencies point **inward only**: transport → adapters → domain, never the reverse.

Also called "ports & adapters" (Alistair Cockburn) or "clean/onion architecture".

## Where implemented
- `src/portfoliopilot/__init__.py` — the package docstring states the layering rule.
- `src/portfoliopilot/domain/__init__.py:1` — the purity contract for the core.
- `src/portfoliopilot/adapters/__init__.py:1` — the "only place vendor SDKs live" rule.
- `pyproject.toml` `[tool.importlinter]` — the rule enforced as a **build failure**.
- Grep marker: `# CONCEPT: hexagonal-architecture`.

## How it works here
Four packages with a strict dependency direction:

```
api/ , agents/   (transport, workers — the composition root wires everything)
      │
      ▼
adapters/        (Postgres, LiteLLM, yfinance, Redis — vendor SDKs allowed HERE only)
      │
      ▼
domain/          (pure: pydantic models + business rules, zero I/O)
```

The domain defines ports as `typing.Protocol` classes (structural interfaces — no
inheritance required). Adapters implement them. The `api` layer is the *composition
root*: it decides, at startup, which adapter satisfies each port and injects it.
`import-linter` runs in CI with a `forbidden` contract: `portfoliopilot.domain` may
not import `adapters`, `api`, or `agents`. Violating it fails the pipeline.

## Why this design
ADR-001 (modular monolith) + ADR-006 (maintainability). For a 1-person project,
microservices are "ops theater", but we still want the *option* to extract services
later and the ability to swap vendors (Claude→Bedrock, pgvector→OpenSearch) without a
rewrite. Hexagonal boundaries give both: swapping a vendor is a one-adapter change,
and a module with a clean port can be lifted into its own service when a real scaling
trigger appears. It also satisfies the CLAUDE.md rule *"LLM access only through the
provider abstraction — never import provider SDKs in domain code."*

## Pros / Cons
- **Pros:** vendor-swap = one file; domain is trivially unit-testable with fakes (no
  DB/network); boundaries make the codebase legible; enables later service extraction.
- **Cons:** more indirection and boilerplate than "just call the SDK"; a discipline you
  must *enforce* (hence import-linter) or it rots; overkill for a throwaway script.

## Alternatives
- **Layered / "just use the framework"** (routes call the ORM call the vendor SDK
  directly): faster to write, fine for CRUD apps with no swap requirement. Rejected
  here because vendor-agnosticism and testability are explicit project goals.
- **Full microservices from day one:** real isolation, but massive ops cost for one
  developer. Rejected (ADR-001). *When you'd choose it:* independent scaling/teams.
- **Clean Architecture (Uncle Bob) with use-case/interactor classes:** essentially the
  same idea with more ceremony (explicit interactor objects). We use the lighter
  Protocol-based form; you'd add the ceremony on a larger team needing rigid contracts.

## Interview Q&A
- **Q:** How do you keep the LLM vendor swappable? **A:** The domain depends on an
  `LLMProvider` *port* (a Protocol); the only implementation, a LiteLLM adapter, lives
  in `adapters/`. import-linter fails the build if domain imports any vendor SDK, so
  the boundary can't silently erode.
- **Q:** Isn't this over-engineering for a demo? **A:** The enforcement is ~10 lines of
  config; the payoff is that every "swap X for Y" question in an interview has a
  one-file answer, and the domain tests need no Docker. I documented the trade-off
  rather than pretending there's none.
- **Q:** How do you enforce the boundary, not just hope for it? **A:** `import-linter`
  runs in CI as an architectural fitness function — "domain must not import adapters"
  is a failing build, not a code-review comment.
