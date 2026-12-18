from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.models import User
from app.schemas.transaction import (
    TransactionCreateRequest,
    TransactionListResponse,
    TransactionResponse,
)
from app.services.transaction import TransactionService

router = APIRouter()


@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    payload: TransactionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Execute a simulated BUY or SELL stock transaction."""
    service = TransactionService(db)
    return await service.execute_transaction(
        user=current_user,
        symbol=payload.symbol,
        transaction_type=payload.transaction_type,
        quantity=payload.quantity,
        price=payload.price,
        notes=payload.notes,
    )


@router.get("", response_model=TransactionListResponse)
async def list_transactions(
    symbol: Optional[str] = Query(default=None),
    transaction_type: Optional[Literal["BUY", "SELL"]] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List authenticated user's transaction history."""
    service = TransactionService(db)
    return await service.list_transactions(
        user_id=current_user.id,
        symbol=symbol,
        transaction_type=transaction_type,
        limit=limit,
        offset=offset,
    )


@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a single transaction record by ID."""
    service = TransactionService(db)
    return await service.get_transaction(user_id=current_user.id, transaction_id=transaction_id)
