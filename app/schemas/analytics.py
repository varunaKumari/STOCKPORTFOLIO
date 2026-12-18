from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class PerformerSummary(BaseModel):
    symbol: str
    name: str
    unrealized_pnl: float
    unrealized_pnl_pct: float
    market_value: float


class AnalyticsOverviewResponse(BaseModel):
    total_portfolio_value: float
    holdings_value: float
    cash_balance: float
    total_cost_basis: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    realized_pnl: float
    total_pnl: float
    total_transactions: int
    holdings_count: int
    top_holding_weight_pct: float
    estimated_annualized_volatility_pct: float
    best_performer: Optional[PerformerSummary] = None
    worst_performer: Optional[PerformerSummary] = None


class SectorAllocationItem(BaseModel):
    sector: str
    market_value: float
    cost_basis: float
    weight_pct: float
    holdings_count: int
    unrealized_pnl: float


class HoldingAllocationItem(BaseModel):
    symbol: str
    name: str
    sector: Optional[str] = None
    market_value: float
    weight_pct: float


class AllocationResponse(BaseModel):
    total_holdings_value: float
    by_sector: List[SectorAllocationItem]
    by_holding: List[HoldingAllocationItem]


class PerformancePoint(BaseModel):
    date: datetime
    holdings_value: float
    daily_return_pct: float
    cumulative_return_pct: float


class PerformanceResponse(BaseModel):
    days: int
    start_value: float
    end_value: float
    total_return_pct: float
    max_drawdown_pct: float
    series: List[PerformancePoint]
