from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class PricePointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: datetime
    open_price: Optional[float] = None
    high_price: Optional[float] = None
    low_price: Optional[float] = None
    close_price: float
    volume: Optional[int] = None


class StockSummaryResponse(BaseModel):
    symbol: str
    name: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    currency: str = "USD"
    exchange: Optional[str] = None
    latest_price: Optional[float] = None
    previous_close: Optional[float] = None
    daily_change: float = 0.0
    daily_change_pct: float = 0.0
    volume: Optional[int] = None
    last_synced_at: Optional[datetime] = None


class StockDetailResponse(StockSummaryResponse):
    period_high_30d: Optional[float] = None
    period_low_30d: Optional[float] = None
    avg_volume_30d: Optional[float] = None
    sma_7: Optional[float] = None
    sma_20: Optional[float] = None
    price_records_count: int = 0


class StockHistoryResponse(BaseModel):
    symbol: str
    name: str
    count: int
    period_return_pct: float
    period_high: Optional[float] = None
    period_low: Optional[float] = None
    volatility_pct: float
    prices: List[PricePointResponse]


class ETLRefreshRequest(BaseModel):
    symbols: Optional[List[str]] = None
    use_mock_data: Optional[bool] = None


class ETLStatusResponse(BaseModel):
    source: str
    use_mock_data: bool
    tracked_tickers: int
    total_price_records: int
    last_synced_at: Optional[datetime] = None
    configured_tickers: List[str]


class ETLRefreshResponse(BaseModel):
    status: str
    processed: int
    succeeded: int
    failed: int
    records_added: int
    symbols: List[str]
