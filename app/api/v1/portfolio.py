import logging
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.models import User
from app.schemas.portfolio import (
    CashBalanceResponse,
    CashDepositRequest,
    PortfolioResponse,
    PortfolioSummaryResponse,
)
from app.services.portfolio import PortfolioService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("", response_model=PortfolioResponse)
async def get_portfolio(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get authenticated user's stock holdings, cash balance, and valuations."""
    service = PortfolioService(db)
    portfolio_data = await service.get_user_portfolio(current_user.id)
    logger.info(
        "Portfolio retrieved for %s: %d holdings, value $%.2f",
        current_user.email,
        len(portfolio_data["holdings"]),
        portfolio_data["totalValue"],
    )
    return portfolio_data


@router.get("/summary", response_model=PortfolioSummaryResponse)
async def get_portfolio_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get concise portfolio valuation, realized/unrealized P&L, and return summary."""
    service = PortfolioService(db)
    return await service.get_portfolio_summary(current_user.id)


@router.post("/deposit", response_model=CashBalanceResponse)
async def deposit_cash(
    payload: CashDepositRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Deposit simulated USD funds into the authenticated user's cash balance."""
    service = PortfolioService(db)
    return await service.deposit_cash(current_user, payload.amount)
