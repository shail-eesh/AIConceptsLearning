"""Domain ports — the interfaces the core needs from the outside world.

CONCEPT: repository pattern & ports as Protocols
(see docs/concepts/repository-pattern-ports.md)

A *port* describes a capability the domain requires ("store and retrieve holdings")
WITHOUT naming a technology. Adapters in `portfoliopilot.adapters` provide concrete
implementations (Postgres now, could be anything later). The domain depends only on
these abstractions — the essence of the Dependency Inversion Principle and of
hexagonal architecture (ADR-001, ADR-006).

WHY `typing.Protocol` instead of `abc.ABC`:
  * Structural typing ("duck typing, checked"): an adapter satisfies the port simply
    by having the right methods — it need not inherit anything. This keeps adapters
    decoupled from the domain even at the class level.
  * mypy verifies conformance statically, so a mismatch is a build error.

These Protocols are `async` because the real adapter talks to Postgres over the
network; making the port async keeps that reality from leaking as a surprise later.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from portfoliopilot.domain.models import Holding, Watchlist


@runtime_checkable
class PortfolioRepository(Protocol):
    """Persistence for a user's holdings.

    `owner` scopes every operation to one user's portfolio. In Phase 1 it defaults to
    the demo user; auth (Week C) will pass the authenticated principal instead.
    """

    async def add_holding(self, holding: Holding, *, owner: str) -> Holding:
        """Persist a new holding; returns it with its assigned `id`."""
        ...

    async def list_holdings(self, *, owner: str) -> list[Holding]:
        """Return all holdings for `owner` (empty list if none)."""
        ...

    async def get_holding(self, holding_id: int, *, owner: str) -> Holding | None:
        """Return one holding by id, or None if it doesn't exist for `owner`."""
        ...

    async def delete_holding(self, holding_id: int, *, owner: str) -> bool:
        """Delete a holding; return True if a row was removed, False if not found."""
        ...


@runtime_checkable
class WatchlistRepository(Protocol):
    """Persistence for a user's named watchlists."""

    async def get_watchlist(self, name: str, *, owner: str) -> Watchlist | None:
        """Return a watchlist by name, or None if it doesn't exist for `owner`."""
        ...

    async def save_watchlist(self, watchlist: Watchlist, *, owner: str) -> Watchlist:
        """Create or replace a watchlist (upsert by name)."""
        ...

    async def list_watchlists(self, *, owner: str) -> list[Watchlist]:
        """Return all watchlists for `owner`."""
        ...
