from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class WatchlistCreateRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    target_price: Optional[float] = Field(default=None, gt=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class WatchlistUpdateRequest(BaseModel):
    target_price: Optional[float] = Field(default=None, gt=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class WatchlistItemResponse(BaseModel):
    id: int
    symbol: str
    name: str
    sector: Optional[str] = None
    current_price: Optional[float] = None
    daily_change_pct: float = 0.0
    target_price: Optional[float] = None
    distance_to_target_pct: Optional[float] = None
    notes: Optional[str] = None
    created_at: datetime


class WatchlistListResponse(BaseModel):
    items: List[WatchlistItemResponse]
    total: int
