from typing import List, Optional
from pydantic import BaseModel, Field


class HoldingResponse(BaseModel):
    ticker: str
    name: str
    sector: Optional[str] = None
    qty: int
    averageCost: float
    price: float
    dailyChangePct: float
    value: float
    costBasis: float
    unrealizedPnl: float
    unrealizedPnlPct: float
    weightPct: float


class PortfolioResponse(BaseModel):
    holdings: List[HoldingResponse]
    cashBalance: float
    holdingsValue: float
    totalInvested: float
    totalValue: float
    totalUnrealizedPnl: float
    totalUnrealizedPnlPct: float
    dailyPnl: float
    dailyPnlPct: float


class PortfolioSummaryResponse(BaseModel):
    holdingsCount: int
    cashBalance: float
    holdingsValue: float
    totalInvested: float
    totalValue: float
    unrealizedPnl: float
    realizedPnl: float
    totalReturnPct: float


class CashDepositRequest(BaseModel):
    amount: float = Field(..., gt=0, le=10_000_000)


class CashBalanceResponse(BaseModel):
    cashBalance: float
    depositedAmount: float
