"""Holdings CRUD endpoints (/v1/holdings).

CONCEPT: fastapi-di-versioning. Routers are thin: validate input (Pydantic did it),
call the repository *port* (injected), map to a response. No business logic, no SQL —
those live in the domain and the adapter respectively.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from portfoliopilot.api.dependencies import get_current_owner, get_portfolio_repository
from portfoliopilot.api.schemas import HoldingCreate
from portfoliopilot.domain.models import Holding
from portfoliopilot.domain.ports import PortfolioRepository

router = APIRouter(prefix="/v1/holdings", tags=["holdings"])


@router.post("", response_model=Holding, status_code=status.HTTP_201_CREATED)
async def create_holding(
    payload: HoldingCreate,
    repo: PortfolioRepository = Depends(get_portfolio_repository),
    owner: str = Depends(get_current_owner),
) -> Holding:
    holding = Holding(
        ticker=payload.ticker,
        quantity=payload.quantity,
        buy_price=payload.buy_price,
        buy_date=payload.buy_date,
    )
    return await repo.add_holding(holding, owner=owner)


@router.get("", response_model=list[Holding])
async def list_holdings(
    repo: PortfolioRepository = Depends(get_portfolio_repository),
    owner: str = Depends(get_current_owner),
) -> list[Holding]:
    return await repo.list_holdings(owner=owner)


@router.get("/{holding_id}", response_model=Holding)
async def get_holding(
    holding_id: int,
    repo: PortfolioRepository = Depends(get_portfolio_repository),
    owner: str = Depends(get_current_owner),
) -> Holding:
    holding = await repo.get_holding(holding_id, owner=owner)
    if holding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Holding not found")
    return holding


@router.delete("/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_holding(
    holding_id: int,
    repo: PortfolioRepository = Depends(get_portfolio_repository),
    owner: str = Depends(get_current_owner),
) -> None:
    deleted = await repo.delete_holding(holding_id, owner=owner)
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Holding not found")
