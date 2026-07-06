"""PortfolioPilot — AI portfolio assistant core package.

Layout follows the **hexagonal (ports & adapters) architecture** (ADR-001, ADR-006):

    domain/     Pure business logic. No frameworks, no I/O, no LLM/DB imports.
                Depends on nothing outward. This is the part you protect.
    adapters/   Implementations of the domain's *ports* (Postgres, LiteLLM,
                quote APIs, Redis). The only place vendor SDKs may be imported.
    api/        Transport layer: FastAPI routers, HTMX views, SSE streaming.
    agents/     Bounded agent runtimes & background workers (Phase 3+).

The dependency rule points inward only: api/agents -> adapters -> domain.
`import-linter` enforces this in CI (see pyproject.toml [tool.importlinter]).

See docs/concepts/hexagonal-architecture.md for the full why/how.
"""

__version__ = "0.1.0"
