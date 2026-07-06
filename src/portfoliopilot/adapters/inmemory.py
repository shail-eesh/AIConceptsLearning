"""In-memory fake repositories.

CONCEPT: fakes vs mocks (see docs/concepts/repository-pattern-ports.md)

A *fake* is a real, working implementation of a port that happens to keep its data in
a dict instead of a database. It behaves like the real thing (assigns ids, enforces
ownership, upserts) — just without I/O.

WHY a fake, not a mock:
  * A mock asserts "method X was called with Y" — it tests *interactions* and drifts
    from reality when the code changes. A fake lets tests assert *behavior* ("after I
    add a holding, listing returns it"), which is what we actually care about.
  * Because a fake satisfies the same Protocol as the Postgres adapter, the domain and
    API code under test runs identically against both. Fast unit tests use the fake;
    a few integration tests exercise the real Postgres adapter to catch SQL mistakes.
  * Bonus: this fake also powers a "demo offline" mode when no database is available.
"""

from __future__ import annotations

from itertools import count

from portfoliopilot.domain.llm import Message
from portfoliopilot.domain.models import Holding, Watchlist


class InMemoryPortfolioRepository:
    """Dict-backed holdings store implementing `PortfolioRepository`."""

    def __init__(self) -> None:
        # keyed by holding id; the counter mimics a DB autoincrement.
        self._rows: dict[int, tuple[str, Holding]] = {}
        self._ids = count(1)

    async def add_holding(self, holding: Holding, *, owner: str) -> Holding:
        new_id = next(self._ids)
        stored = holding.model_copy(update={"id": new_id})
        self._rows[new_id] = (owner, stored)
        return stored

    async def list_holdings(self, *, owner: str) -> list[Holding]:
        return [h for (o, h) in self._rows.values() if o == owner]

    async def get_holding(self, holding_id: int, *, owner: str) -> Holding | None:
        entry = self._rows.get(holding_id)
        if entry is None or entry[0] != owner:
            return None
        return entry[1]

    async def delete_holding(self, holding_id: int, *, owner: str) -> bool:
        entry = self._rows.get(holding_id)
        if entry is None or entry[0] != owner:
            return False
        del self._rows[holding_id]
        return True


class InMemoryWatchlistRepository:
    """Dict-backed watchlist store implementing `WatchlistRepository`."""

    def __init__(self) -> None:
        # keyed by (owner, name) to mirror the DB's unique constraint.
        self._rows: dict[tuple[str, str], Watchlist] = {}

    async def get_watchlist(self, name: str, *, owner: str) -> Watchlist | None:
        return self._rows.get((owner, name))

    async def save_watchlist(self, watchlist: Watchlist, *, owner: str) -> Watchlist:
        self._rows[(owner, watchlist.name)] = watchlist
        return watchlist

    async def list_watchlists(self, *, owner: str) -> list[Watchlist]:
        return [wl for (o, _name), wl in self._rows.items() if o == owner]


class InMemorySessionStore:
    """Dict-backed chat history implementing `SessionStore`.

    Process-local: fine for the single-worker demo and for tests. Multi-worker deploys use
    `RedisSessionStore` so all workers share history (documented trade-off).
    """

    def __init__(self) -> None:
        self._sessions: dict[str, list[Message]] = {}

    async def get_history(self, session_id: str) -> list[Message]:
        # Return a copy so callers can't mutate our stored list.
        return list(self._sessions.get(session_id, []))

    async def append(self, session_id: str, message: Message) -> None:
        self._sessions.setdefault(session_id, []).append(message)

    async def clear(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
