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

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from portfoliopilot.domain.guardrails import ClassifierCheck, ClassifierResult
from portfoliopilot.domain.llm import Message
from portfoliopilot.domain.models import Holding, Quote, Watchlist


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


@runtime_checkable
class QuoteProvider(Protocol):
    """Source of (delayed) market prices.

    A port over "something that can tell me the current price of a ticker". The real
    adapter calls a free delayed API (yfinance); a fake adapter returns deterministic
    prices for tests and offline demos. Batch `get_quotes` exists so callers can fetch a
    whole portfolio's prices in one round trip instead of N sequential calls.
    """

    async def get_quote(self, ticker: str) -> Quote | None:
        """Return the latest delayed quote for one ticker, or None if unavailable."""
        ...

    async def get_quotes(self, tickers: Sequence[str]) -> dict[str, Quote]:
        """Return quotes for many tickers, keyed by ticker. Missing ones are omitted."""
        ...


@runtime_checkable
class SessionStore(Protocol):
    """Persistence for per-conversation chat history (multi-turn memory).

    Keyed by an opaque `session_id`. In Phase 1 this holds the user/assistant text turns;
    the chat engine adds tool messages within a single turn but they aren't persisted
    across turns (memory stays compact).
    """

    async def get_history(self, session_id: str) -> list[Message]:
        """Return the conversation so far (empty list for a new session)."""
        ...

    async def append(self, session_id: str, message: Message) -> None:
        """Append one message to the session history."""
        ...

    async def clear(self, session_id: str) -> None:
        """Forget a session's history (the 'reset chat' action)."""
        ...


@runtime_checkable
class RateLimiter(Protocol):
    """Decides whether a caller may proceed, given a key and a per-window budget.

    Backs the cost-DoS defense (ADR-004): a runaway client (or a token-spend attack) is
    capped per user per minute. Redis-backed in prod; in-memory for dev/tests.
    """

    async def allow(self, key: str, *, limit: int, window_seconds: int) -> bool:
        """Return True if this hit is within the limit for the current window."""
        ...


@runtime_checkable
class TextClassifier(Protocol):
    """Answers one fixed multiple-choice question about a text, with a probability per option.

    Implemented by a discriminative decision model (Gemini Decisions) or by an LLM prompted
    to pick an option. The guardrail compares the probability to a threshold (ADR-010).
    """

    @property
    def name(self) -> str:
        """Human-readable name for the trace, e.g. 'Gemini Decisions (gemini-decision-1)'."""
        ...

    async def classify(self, text: str, check: ClassifierCheck) -> ClassifierResult:
        """Score `text` against `check.options`. Raises on provider failure."""
        ...
