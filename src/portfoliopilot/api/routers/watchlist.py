"""Watchlist endpoints (/v1/watchlists)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from portfoliopilot.api.dependencies import get_current_owner, get_watchlist_repository
from portfoliopilot.api.schemas import WatchlistCreate
from portfoliopilot.domain.models import Watchlist
from portfoliopilot.domain.ports import WatchlistRepository

router = APIRouter(prefix="/v1/watchlists", tags=["watchlists"])


@router.put("", response_model=Watchlist)
async def save_watchlist(
    payload: WatchlistCreate,
    repo: WatchlistRepository = Depends(get_watchlist_repository),
    owner: str = Depends(get_current_owner),
) -> Watchlist:
    # PUT (upsert): create or replace by name. Watchlist.create normalizes + dedupes.
    watchlist = Watchlist.create(name=payload.name, tickers=payload.tickers)
    return await repo.save_watchlist(watchlist, owner=owner)


@router.get("", response_model=list[Watchlist])
async def list_watchlists(
    repo: WatchlistRepository = Depends(get_watchlist_repository),
    owner: str = Depends(get_current_owner),
) -> list[Watchlist]:
    return await repo.list_watchlists(owner=owner)


@router.get("/{name}", response_model=Watchlist)
async def get_watchlist(
    name: str,
    repo: WatchlistRepository = Depends(get_watchlist_repository),
    owner: str = Depends(get_current_owner),
) -> Watchlist:
    watchlist = await repo.get_watchlist(name, owner=owner)
    if watchlist is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Watchlist not found")
    return watchlist
