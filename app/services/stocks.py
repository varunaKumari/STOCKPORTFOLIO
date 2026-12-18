import math
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from sqlalchemy import asc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utc_now
from app.core.exceptions import NotFoundError
from app.models.models import Price, Ticker
from app.services.market_helpers import compute_daily_change, get_latest_and_previous_prices


class StockService:
    """Service layer for tracked stocks, quotes, moving averages, and historical prices."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_stocks(
        self,
        search: Optional[str] = None,
        sector: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List tracked tickers with latest close price and daily change."""
        query = select(Ticker).order_by(Ticker.symbol)
        if search:
            pattern = f"%{search.strip()}%"
            query = query.where(
                or_(Ticker.symbol.ilike(pattern), Ticker.name.ilike(pattern))
            )
        if sector:
            query = query.where(Ticker.sector.ilike(sector.strip()))

        res = await self.db.execute(query.limit(limit).offset(offset))
        tickers = list(res.scalars().all())
        if not tickers:
            return []

        prices_map = await get_latest_and_previous_prices(
            self.db, [t.id for t in tickers]
        )

        items: List[Dict[str, Any]] = []
        for ticker in tickers:
            p = prices_map.get(ticker.id, {})
            latest = p.get("latest")
            prev = p.get("previous")
            latest_close = round(float(latest.close_price), 2) if latest else None
            prev_close = round(float(prev.close_price), 2) if prev else None
            change, change_pct = (
                compute_daily_change(float(latest.close_price), float(prev.close_price) if prev else None)
                if latest
                else (0.0, 0.0)
            )
            items.append(
                {
                    "symbol": ticker.symbol,
                    "name": ticker.name,
                    "sector": ticker.sector,
                    "industry": ticker.industry,
                    "currency": ticker.currency,
                    "exchange": ticker.exchange,
                    "latest_price": latest_close,
                    "previous_close": prev_close,
                    "daily_change": change,
                    "daily_change_pct": change_pct,
                    "volume": int(latest.volume) if latest and latest.volume is not None else None,
                    "last_synced_at": ticker.last_synced_at,
                }
            )
        return items

    async def get_stock_detail(self, symbol: str) -> Dict[str, Any]:
        """Return detailed stock metadata, quote, and 30-day technical indicators."""
        clean_symbol = symbol.strip().upper()
        ticker_res = await self.db.execute(
            select(Ticker).where(Ticker.symbol == clean_symbol)
        )
        ticker = ticker_res.scalar_one_or_none()
        if not ticker:
            raise NotFoundError(f"Stock '{clean_symbol}' not found")

        prices_res = await self.db.execute(
            select(Price)
            .where(Price.ticker_id == ticker.id)
            .order_by(asc(Price.date))
        )
        all_prices = list(prices_res.scalars().all())
        latest = all_prices[-1] if all_prices else None
        prev = all_prices[-2] if len(all_prices) >= 2 else None

        latest_close = round(float(latest.close_price), 2) if latest else None
        prev_close = round(float(prev.close_price), 2) if prev else None
        change, change_pct = (
            compute_daily_change(
                float(latest.close_price),
                float(prev.close_price) if prev else None,
            )
            if latest
            else (0.0, 0.0)
        )

        recent_30 = all_prices[-30:]
        closes_30 = [float(p.close_price) for p in recent_30]
        highs_30 = [float(p.high_price or p.close_price) for p in recent_30]
        lows_30 = [float(p.low_price or p.close_price) for p in recent_30]
        vols_30 = [int(p.volume) for p in recent_30 if p.volume is not None]

        sma_7 = (
            round(sum(closes_30[-7:]) / len(closes_30[-7:]), 2)
            if len(closes_30) >= 7
            else None
        )
        sma_20 = (
            round(sum(closes_30[-20:]) / len(closes_30[-20:]), 2)
            if len(closes_30) >= 20
            else None
        )

        return {
            "symbol": ticker.symbol,
            "name": ticker.name,
            "sector": ticker.sector,
            "industry": ticker.industry,
            "currency": ticker.currency,
            "exchange": ticker.exchange,
            "latest_price": latest_close,
            "previous_close": prev_close,
            "daily_change": change,
            "daily_change_pct": change_pct,
            "volume": int(latest.volume) if latest and latest.volume is not None else None,
            "last_synced_at": ticker.last_synced_at,
            "period_high_30d": round(max(highs_30), 2) if highs_30 else None,
            "period_low_30d": round(min(lows_30), 2) if lows_30 else None,
            "avg_volume_30d": round(sum(vols_30) / len(vols_30), 0) if vols_30 else None,
            "sma_7": sma_7,
            "sma_20": sma_20,
            "price_records_count": len(all_prices),
        }

    async def get_stock_history(
        self,
        symbol: str,
        days: int = 30,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Return historical OHLCV bars and return/volatility statistics for a ticker."""
        clean_symbol = symbol.strip().upper()
        ticker_res = await self.db.execute(
            select(Ticker).where(Ticker.symbol == clean_symbol)
        )
        ticker = ticker_res.scalar_one_or_none()
        if not ticker:
            raise NotFoundError(f"Stock '{clean_symbol}' not found")

        effective_end = end_date or utc_now()
        effective_start = start_date or (effective_end - timedelta(days=days))

        prices_res = await self.db.execute(
            select(Price)
            .where(
                Price.ticker_id == ticker.id,
                Price.date >= effective_start,
                Price.date <= effective_end,
            )
            .order_by(asc(Price.date))
        )
        prices = list(prices_res.scalars().all())

        period_return_pct = 0.0
        period_high: Optional[float] = None
        period_low: Optional[float] = None
        volatility_pct = 0.0

        if prices:
            closes = [float(p.close_price) for p in prices]
            highs = [float(p.high_price or p.close_price) for p in prices]
            lows = [float(p.low_price or p.close_price) for p in prices]
            period_high = round(max(highs), 2)
            period_low = round(min(lows), 2)

            if len(closes) >= 2 and closes[0] > 0:
                period_return_pct = round(((closes[-1] - closes[0]) / closes[0]) * 100.0, 2)
                daily_returns = [
                    (closes[i] - closes[i - 1]) / closes[i - 1]
                    for i in range(1, len(closes))
                    if closes[i - 1] > 0
                ]
                if len(daily_returns) >= 2:
                    mean_r = sum(daily_returns) / len(daily_returns)
                    variance = sum((r - mean_r) ** 2 for r in daily_returns) / (
                        len(daily_returns) - 1
                    )
                    volatility_pct = round(math.sqrt(variance) * math.sqrt(252) * 100.0, 2)

        return {
            "symbol": ticker.symbol,
            "name": ticker.name,
            "count": len(prices),
            "period_return_pct": period_return_pct,
            "period_high": period_high,
            "period_low": period_low,
            "volatility_pct": volatility_pct,
            "prices": prices,
        }
