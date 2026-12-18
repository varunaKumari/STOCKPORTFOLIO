from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.models import User
from app.schemas.stock import (
    StockDetailResponse,
    StockHistoryResponse,
    StockSummaryResponse,
)
from app.services.stocks import StockService

router = APIRouter()


@router.get("", response_model=List[StockSummaryResponse])
async def list_stocks(
    search: Optional[str] = Query(default=None, description="Filter by symbol or company name"),
    sector: Optional[str] = Query(default=None, description="Filter by sector"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List tracked stocks with latest close prices and daily changes."""
    service = StockService(db)
    return await service.list_stocks(search=search, sector=sector, limit=limit, offset=offset)


@router.get("/{symbol}", response_model=StockDetailResponse)
async def get_stock_detail(
    symbol: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get detailed quote, 30-day range, and simple moving averages for a ticker."""
    service = StockService(db)
    return await service.get_stock_detail(symbol)


@router.get("/{symbol}/history", response_model=StockHistoryResponse)
async def get_stock_history(
    symbol: str,
    days: int = Query(default=30, ge=1, le=3650),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get historical OHLCV bars and period return/volatility metrics for a ticker."""
    service = StockService(db)
    return await service.get_stock_history(
        symbol=symbol,
        days=days,
        start_date=start_date,
        end_date=end_date,
    )
