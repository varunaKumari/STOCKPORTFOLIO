from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class TransactionCreateRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    transaction_type: Literal["BUY", "SELL"]
    quantity: int = Field(..., gt=0, le=1_000_000)
    price: Optional[float] = Field(default=None, gt=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    name: str
    transaction_type: str
    quantity: int
    price: float
    total_amount: float
    realized_pnl: Optional[float] = None
    notes: Optional[str] = None
    executed_at: datetime
    cash_balance_after: Optional[float] = None


class TransactionListResponse(BaseModel):
    items: List[TransactionResponse]
    total: int
    limit: int
    offset: int
