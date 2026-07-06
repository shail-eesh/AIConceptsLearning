"""Behavior tests for the in-memory fake repositories.

We test *behavior* ("add then list returns it", "ownership is enforced"), not
interactions. Because the fake satisfies the same ports as the Postgres adapter, these
tests pin the contract every implementation must honor.

`_port_conformance` also gives mypy a static check that the fakes actually satisfy the
Protocols — if a method signature drifts, `uv run mypy` fails.
"""

from datetime import date
from decimal import Decimal

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.domain.models import Holding, Watchlist
from portfoliopilot.domain.ports import PortfolioRepository, WatchlistRepository


def _port_conformance() -> tuple[PortfolioRepository, WatchlistRepository]:
    # Static (mypy) proof the fakes satisfy the ports. Not called at runtime.
    return InMemoryPortfolioRepository(), InMemoryWatchlistRepository()


def _holding(ticker: str = "TCS") -> Holding:
    return Holding(
        ticker=ticker,
        quantity=Decimal("10"),
        buy_price=Decimal("100"),
        buy_date=date(2025, 1, 1),
    )


class TestInMemoryPortfolioRepository:
    async def test_add_assigns_id_and_list_returns_it(self) -> None:
        repo = InMemoryPortfolioRepository()
        saved = await repo.add_holding(_holding(), owner="alice")
        assert saved.id is not None
        holdings = await repo.list_holdings(owner="alice")
        assert holdings == [saved]

    async def test_ownership_isolation(self) -> None:
        repo = InMemoryPortfolioRepository()
        a = await repo.add_holding(_holding("RELIANCE"), owner="alice")
        await repo.add_holding(_holding("INFY"), owner="bob")
        # Each owner sees only their own holdings.
        assert [h.ticker for h in await repo.list_holdings(owner="alice")] == ["RELIANCE"]
        # bob cannot fetch alice's holding by id.
        assert await repo.get_holding(a.id, owner="bob") is None  # type: ignore[arg-type]

    async def test_delete_returns_flag(self) -> None:
        repo = InMemoryPortfolioRepository()
        saved = await repo.add_holding(_holding(), owner="alice")
        assert await repo.delete_holding(saved.id, owner="alice") is True  # type: ignore[arg-type]
        assert await repo.delete_holding(saved.id, owner="alice") is False  # type: ignore[arg-type]


class TestInMemoryWatchlistRepository:
    async def test_upsert_and_get(self) -> None:
        repo = InMemoryWatchlistRepository()
        wl = Watchlist.create("Core", ["TCS", "INFY"])
        await repo.save_watchlist(wl, owner="alice")
        # Upsert: saving the same name replaces tickers.
        await repo.save_watchlist(Watchlist.create("Core", ["RELIANCE"]), owner="alice")
        got = await repo.get_watchlist("Core", owner="alice")
        assert got is not None
        assert got.tickers == ("RELIANCE",)

    async def test_list_scoped_to_owner(self) -> None:
        repo = InMemoryWatchlistRepository()
        await repo.save_watchlist(Watchlist.create("A", ["TCS"]), owner="alice")
        await repo.save_watchlist(Watchlist.create("B", ["INFY"]), owner="bob")
        assert [wl.name for wl in await repo.list_watchlists(owner="alice")] == ["A"]
