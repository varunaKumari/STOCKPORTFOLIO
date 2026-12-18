from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.models import User
from app.schemas.analytics import (
    AllocationResponse,
    AnalyticsOverviewResponse,
    PerformanceResponse,
)
from app.services.analytics import AnalyticsService

router = APIRouter()


@router.get("/overview", response_model=AnalyticsOverviewResponse)
async def get_analytics_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get portfolio return, realized/unrealized P&L, volatility, and top/bottom performers."""
    service = AnalyticsService(db)
    return await service.get_overview(current_user.id)


@router.get("/allocation", response_model=AllocationResponse)
async def get_allocation(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get portfolio allocation by sector and by individual holding."""
    service = AnalyticsService(db)
    return await service.get_allocation(current_user.id)


@router.get("/performance", response_model=PerformanceResponse)
async def get_performance(
    days: int = Query(default=30, ge=2, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get historical portfolio valuation series, cumulative return, and max drawdown."""
    service = AnalyticsService(db)
    return await service.get_performance(current_user.id, days=days)
