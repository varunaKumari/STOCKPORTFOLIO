from fastapi import APIRouter, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.database import get_db, get_session_factory
from app.models.models import User
from app.schemas.stock import ETLRefreshRequest, ETLRefreshResponse, ETLStatusResponse
from app.services.etl import ETLService

router = APIRouter()


@router.get("/status", response_model=ETLStatusResponse)
async def get_etl_status(
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Inspect current StockPortfolio ETL inventory and last sync timestamp."""
    return await ETLService.get_status(db)


@router.post("/refresh", response_model=ETLRefreshResponse)
async def trigger_etl_refresh(
    payload: ETLRefreshRequest = Body(default=ETLRefreshRequest()),
    _current_user: User = Depends(get_current_user),
    session_factory=Depends(get_session_factory),
):
    """Trigger an incremental market data ETL sync for configured or requested symbols."""
    service = ETLService(
        use_mock_data=payload.use_mock_data,
        session_factory=session_factory,
    )
    return await service.run_etl(symbols=payload.symbols)
