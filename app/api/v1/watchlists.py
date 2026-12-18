from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.models import User
from app.schemas.watchlist import (
    WatchlistCreateRequest,
    WatchlistItemResponse,
    WatchlistListResponse,
    WatchlistUpdateRequest,
)
from app.services.watchlist import WatchlistService

router = APIRouter()


@router.get("", response_model=WatchlistListResponse)
async def list_watchlist(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List stocks on the authenticated user's watchlist."""
    service = WatchlistService(db)
    return await service.list_watchlist(current_user.id)


@router.post("", response_model=WatchlistItemResponse, status_code=status.HTTP_201_CREATED)
async def add_watchlist_item(
    payload: WatchlistCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a stock symbol to the user's watchlist."""
    service = WatchlistService(db)
    return await service.add_to_watchlist(
        user_id=current_user.id,
        symbol=payload.symbol,
        target_price=payload.target_price,
        notes=payload.notes,
    )


@router.patch("/{symbol}", response_model=WatchlistItemResponse)
async def update_watchlist_item(
    symbol: str,
    payload: WatchlistUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update target price or notes for a watchlist entry."""
    service = WatchlistService(db)
    return await service.update_watchlist_item(
        user_id=current_user.id,
        symbol=symbol,
        target_price=payload.target_price,
        notes=payload.notes,
    )


@router.delete("/{symbol}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_watchlist_item(
    symbol: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a stock from the user's watchlist."""
    service = WatchlistService(db)
    await service.remove_from_watchlist(user_id=current_user.id, symbol=symbol)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
