"""API integration tests — full HTTP stack, no Postgres, no network.

We build the real app and override just the three provider dependencies with in-memory
fakes. Everything else — routing, Pydantic validation, DI, JSON serialization, status
codes — runs for real. This exercises the composition root end-to-end while staying
fast and deterministic (the DB adapter itself is covered by the repo integration tests).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.api.app import create_app
from portfoliopilot.api.dependencies import (
    get_portfolio_repository,
    get_quote_provider,
    get_watchlist_repository,
)


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    # Shared fake instances so state persists across requests within a test.
    portfolio_repo = InMemoryPortfolioRepository()
    watchlist_repo = InMemoryWatchlistRepository()
    quotes = FakeQuoteProvider()
    app.dependency_overrides[get_portfolio_repository] = lambda: portfolio_repo
    app.dependency_overrides[get_watchlist_repository] = lambda: watchlist_repo
    app.dependency_overrides[get_quote_provider] = lambda: quotes

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_holding_crud_lifecycle(client: AsyncClient) -> None:
    # Create
    create = await client.post(
        "/v1/holdings",
        json={
            "ticker": "reliance",  # lowercase -> normalized to RELIANCE
            "quantity": "15",
            "buy_price": "2450.00",
            "buy_date": "2024-03-12",
        },
    )
    assert create.status_code == 201
    body = create.json()
    assert body["ticker"] == "RELIANCE"
    holding_id = body["id"]

    # List
    listed = await client.get("/v1/holdings")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # Get
    got = await client.get(f"/v1/holdings/{holding_id}")
    assert got.status_code == 200
    # Money serializes to a JSON string — precise, no float.
    assert Decimal(got.json()["buy_price"]) == Decimal("2450.00")

    # Delete, then 404
    assert (await client.delete(f"/v1/holdings/{holding_id}")).status_code == 204
    assert (await client.get(f"/v1/holdings/{holding_id}")).status_code == 404


async def test_create_holding_validation_error(client: AsyncClient) -> None:
    # Negative price violates the Price (gt=0) constraint -> 422 at the boundary.
    resp = await client.post(
        "/v1/holdings",
        json={
            "ticker": "TCS",
            "quantity": "10",
            "buy_price": "-5",
            "buy_date": "2024-01-01",
        },
    )
    assert resp.status_code == 422


async def test_watchlist_upsert_and_dedup(client: AsyncClient) -> None:
    resp = await client.put(
        "/v1/watchlists",
        json={"name": "Core", "tickers": ["TCS", "tcs", " INFY "]},
    )
    assert resp.status_code == 200
    assert resp.json()["tickers"] == ["TCS", "INFY"]  # normalized + deduped

    got = await client.get("/v1/watchlists/Core")
    assert got.status_code == 200
    assert got.json()["tickers"] == ["TCS", "INFY"]


async def test_pnl_endpoint_computes_from_deterministic_prices(client: AsyncClient) -> None:
    # Seed two holdings; FakeQuoteProvider prices: TCS=3980.00, INFY=1620.25.
    await client.post(
        "/v1/holdings",
        json={"ticker": "TCS", "quantity": "10", "buy_price": "3000", "buy_date": "2024-01-01"},
    )
    await client.post(
        "/v1/holdings",
        json={"ticker": "INFY", "quantity": "5", "buy_price": "2000", "buy_date": "2024-01-01"},
    )
    resp = await client.get("/v1/pnl")
    assert resp.status_code == 200
    pnl = resp.json()
    # cost = 30000 + 10000 = 40000; mv = 39800 + 8101.25 = 47901.25; pnl = 7901.25
    assert Decimal(pnl["total_cost_basis"]) == Decimal("40000")
    assert Decimal(pnl["total_market_value"]) == Decimal("47901.25")
    assert Decimal(pnl["total_unrealized_pnl"]) == Decimal("7901.25")
    assert len(pnl["positions"]) == 2
