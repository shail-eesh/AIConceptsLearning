"""Tests for the voice-support endpoints (offline; no DB needed for disambiguate)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from portfoliopilot.api.app import create_app


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_disambiguate_ambiguous(client: AsyncClient) -> None:
    resp = await client.get("/v1/disambiguate", params={"name": "Tata"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["needs_disambiguation"] is True
    assert "TATAMOTORS" in body["candidates"]


async def test_disambiguate_specific(client: AsyncClient) -> None:
    resp = await client.get("/v1/disambiguate", params={"name": "Tata Motors"})
    body = resp.json()
    assert body["needs_disambiguation"] is False
    assert body["candidates"] == ["TATAMOTORS"]
