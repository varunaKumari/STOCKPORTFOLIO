import asyncio
import logging
import math
import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import yfinance as yf
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal, utc_now
from app.models.models import Price, Ticker

logger = logging.getLogger(__name__)

# Mock ticker catalog used when ETL_USE_MOCK_DATA=true or Yahoo Finance rate-limits
MOCK_TICKER_DATA: Dict[str, Dict[str, Any]] = {
    "AAPL": {
        "name": "Apple Inc.",
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "exchange": "NASDAQ",
        "base_price": 192.50,
    },
    "GOOGL": {
        "name": "Alphabet Inc.",
        "sector": "Technology",
        "industry": "Internet Content & Information",
        "exchange": "NASDAQ",
        "base_price": 141.80,
    },
    "MSFT": {
        "name": "Microsoft Corporation",
        "sector": "Technology",
        "industry": "Software - Infrastructure",
        "exchange": "NASDAQ",
        "base_price": 378.91,
    },
    "TSLA": {
        "name": "Tesla, Inc.",
        "sector": "Consumer Cyclical",
        "industry": "Auto Manufacturers",
        "exchange": "NASDAQ",
        "base_price": 242.84,
    },
    "NVDA": {
        "name": "NVIDIA Corporation",
        "sector": "Technology",
        "industry": "Semiconductors",
        "exchange": "NASDAQ",
        "base_price": 140.15,
    },
    "AMZN": {
        "name": "Amazon.com, Inc.",
        "sector": "Consumer Cyclical",
        "industry": "Internet Retail",
        "exchange": "NASDAQ",
        "base_price": 197.50,
    },
    "META": {
        "name": "Meta Platforms, Inc.",
        "sector": "Technology",
        "industry": "Internet Content & Information",
        "exchange": "NASDAQ",
        "base_price": 352.00,
    },
    "JPM": {
        "name": "JPMorgan Chase & Co.",
        "sector": "Financial Services",
        "industry": "Banks - Diversified",
        "exchange": "NYSE",
        "base_price": 225.00,
    },
    "V": {
        "name": "Visa Inc.",
        "sector": "Financial Services",
        "industry": "Credit Services",
        "exchange": "NYSE",
        "base_price": 295.00,
    },
    "WMT": {
        "name": "Walmart Inc.",
        "sector": "Consumer Defensive",
        "industry": "Discount Stores",
        "exchange": "NYSE",
        "base_price": 85.00,
    },
}


class ETLService:
    """Asynchronous Yahoo Finance ETL service with incremental updates and mock fallback."""

    def __init__(
        self,
        use_mock_data: Optional[bool] = None,
        session_factory=None,
    ):
        self.use_mock_data = (
            settings.ETL_USE_MOCK_DATA if use_mock_data is None else use_mock_data
        )
        self.session_factory = session_factory or AsyncSessionLocal

    async def run_etl(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        """Run ETL process concurrently with isolated sessions per ticker."""
        target_symbols = (
            [s.strip().upper() for s in symbols if s.strip()]
            if symbols
            else settings.tickers_list
        )
        # Deduplicate while preserving order
        target_symbols = list(dict.fromkeys(target_symbols))

        logger.info("Starting StockPortfolio ETL for %d tickers: %s", len(target_symbols), target_symbols)
        semaphore = asyncio.Semaphore(settings.ETL_CONCURRENCY)

        tasks = [
            self._process_ticker_isolated(symbol, idx, semaphore)
            for idx, symbol in enumerate(target_symbols)
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        succeeded = 0
        failed = 0
        records_added = 0
        for result in results:
            if isinstance(result, Exception):
                failed += 1
            else:
                succeeded += 1
                records_added += int(result)

        logger.info(
            "StockPortfolio ETL completed: %d succeeded, %d failed, %d records added",
            succeeded,
            failed,
            records_added,
        )
        return {
            "status": "completed" if failed == 0 else "completed_with_errors",
            "processed": len(target_symbols),
            "succeeded": succeeded,
            "failed": failed,
            "records_added": records_added,
            "symbols": target_symbols,
        }

    async def _process_ticker_isolated(
        self,
        symbol: str,
        idx: int,
        semaphore: asyncio.Semaphore,
    ) -> int:
        """Process one ticker in its own AsyncSession under bounded concurrency."""
        async with semaphore:
            if not self.use_mock_data and idx > 0:
                await asyncio.sleep(min(idx * 0.25, 1.5))

            async with self.session_factory() as db:
                try:
                    if self.use_mock_data:
                        return await self._create_mock_data(db, symbol)
                    return await self._fetch_and_store_ticker(db, symbol)
                except Exception as exc:
                    logger.warning("ETL fetch failed for %s: %s", symbol, exc)
                    if self._is_fallback_error(exc):
                        logger.warning(
                            "Falling back to deterministic mock data for %s", symbol
                        )
                        return await self._create_mock_data(db, symbol)
                    raise

    @staticmethod
    def _is_fallback_error(exc: Exception) -> bool:
        msg = str(exc)
        return (
            "429" in msg
            or "Too Many Requests" in msg
            or "Expecting value" in msg
            or "No historical data" in msg
            or "Failed to fetch" in msg
        )

    @staticmethod
    def _sync_fetch_yfinance(
        symbol: str,
        start_date: datetime,
        end_date: datetime,
    ) -> Tuple[Dict[str, Any], Any]:
        """Blocking Yahoo Finance call intended for execution via asyncio.to_thread."""
        yf_ticker = yf.Ticker(symbol)
        try:
            info = yf_ticker.info or {}
        except Exception:
            info = {}
        hist = yf_ticker.history(start=start_date, end=end_date)
        return info, hist

    @staticmethod
    def _normalize_day(dt: datetime) -> datetime:
        """Normalize a datetime to naive UTC midnight for consistent daily keys."""
        if dt.tzinfo is not None:
            dt = dt.astimezone(tz=None).replace(tzinfo=None)
        return datetime(dt.year, dt.month, dt.day)

    async def _fetch_and_store_ticker(self, db: AsyncSession, symbol: str) -> int:
        """Fetch incremental Yahoo Finance data and persist new daily prices."""
        result = await db.execute(select(Ticker).where(Ticker.symbol == symbol))
        db_ticker = result.scalar_one_or_none()

        end_date = utc_now()
        if db_ticker:
            max_date_res = await db.execute(
                select(func.max(Price.date)).where(Price.ticker_id == db_ticker.id)
            )
            max_date = max_date_res.scalar_one_or_none()
            if max_date is not None:
                start_date = max_date - timedelta(days=2)
            else:
                start_date = end_date - timedelta(days=settings.ETL_LOOKBACK_DAYS)
        else:
            start_date = end_date - timedelta(days=settings.ETL_LOOKBACK_DAYS)

        info, hist = await asyncio.to_thread(
            self._sync_fetch_yfinance, symbol, start_date, end_date
        )

        if hist is None or hist.empty:
            raise ValueError(f"No historical data available for {symbol}")

        now = utc_now()
        if not db_ticker:
            db_ticker = Ticker(
                symbol=symbol,
                name=info.get("longName") or info.get("shortName") or symbol,
                sector=info.get("sector") or "Unknown",
                industry=info.get("industry"),
                currency=info.get("currency") or "USD",
                exchange=info.get("exchange"),
                last_synced_at=now,
            )
            db.add(db_ticker)
            await db.commit()
            await db.refresh(db_ticker)
            logger.info("Created ticker %s (%s)", symbol, db_ticker.name)
        else:
            db_ticker.name = info.get("longName") or info.get("shortName") or db_ticker.name
            db_ticker.sector = info.get("sector") or db_ticker.sector
            db_ticker.industry = info.get("industry") or db_ticker.industry
            db_ticker.currency = info.get("currency") or db_ticker.currency
            db_ticker.exchange = info.get("exchange") or db_ticker.exchange
            db_ticker.last_synced_at = now
            db_ticker.updated_at = now
            await db.commit()

        existing_dates_res = await db.execute(
            select(Price.date).where(Price.ticker_id == db_ticker.id)
        )
        existing_dates = {d[0].date() for d in existing_dates_res.fetchall()}

        prices_to_add: List[Price] = []
        for idx_date, row in hist.iterrows():
            raw_dt = idx_date.to_pydatetime()
            norm_dt = datetime(raw_dt.year, raw_dt.month, raw_dt.day)
            if norm_dt.date() in existing_dates:
                continue

            close_val = float(row["Close"])
            if math.isnan(close_val):
                continue

            open_val = float(row["Open"]) if not math.isnan(float(row["Open"])) else close_val
            high_val = float(row["High"]) if not math.isnan(float(row["High"])) else close_val
            low_val = float(row["Low"]) if not math.isnan(float(row["Low"])) else close_val
            vol_val = int(row["Volume"]) if not math.isnan(float(row["Volume"])) else 0

            prices_to_add.append(
                Price(
                    ticker_id=db_ticker.id,
                    date=norm_dt,
                    open_price=round(open_val, 4),
                    high_price=round(high_val, 4),
                    low_price=round(low_val, 4),
                    close_price=round(close_val, 4),
                    volume=vol_val,
                )
            )
            existing_dates.add(norm_dt.date())

        if prices_to_add:
            db.add_all(prices_to_add)
            await db.commit()

        logger.info("Stored %d incremental price records for %s", len(prices_to_add), symbol)
        return len(prices_to_add)

    async def _create_mock_data(self, db: AsyncSession, symbol: str) -> int:
        """Create deterministic realistic mock ticker & OHLCV records."""
        mock_info = MOCK_TICKER_DATA.get(
            symbol,
            {
                "name": f"{symbol} Inc.",
                "sector": "Unknown",
                "industry": "General",
                "exchange": "NASDAQ",
                "base_price": 100.0,
            },
        )

        result = await db.execute(select(Ticker).where(Ticker.symbol == symbol))
        db_ticker = result.scalar_one_or_none()
        now = utc_now()

        if not db_ticker:
            db_ticker = Ticker(
                symbol=symbol,
                name=mock_info["name"],
                sector=mock_info["sector"],
                industry=mock_info.get("industry"),
                currency="USD",
                exchange=mock_info.get("exchange"),
                last_synced_at=now,
            )
            db.add(db_ticker)
            await db.commit()
            await db.refresh(db_ticker)
        else:
            db_ticker.last_synced_at = now
            await db.commit()

        existing_dates_res = await db.execute(
            select(Price.date).where(Price.ticker_id == db_ticker.id)
        )
        existing_dates = {d[0].date() for d in existing_dates_res.fetchall()}

        end_day = datetime(now.year, now.month, now.day)
        start_day = end_day - timedelta(days=min(settings.ETL_LOOKBACK_DAYS, 60))

        rng = random.Random(f"stockportfolio-{symbol}")
        current_price = float(mock_info["base_price"]) * rng.uniform(0.95, 1.05)

        prices_to_add: List[Price] = []
        cursor = start_day
        while cursor <= end_day:
            if cursor.weekday() < 5 and cursor.date() not in existing_dates:
                daily_change = rng.uniform(-0.025, 0.028)
                current_price = max(1.0, current_price * (1.0 + daily_change))

                open_price = current_price * rng.uniform(0.99, 1.01)
                high_price = max(open_price, current_price) * rng.uniform(1.0, 1.02)
                low_price = min(open_price, current_price) * rng.uniform(0.98, 1.0)
                volume = int(rng.uniform(25_000_000, 120_000_000))

                prices_to_add.append(
                    Price(
                        ticker_id=db_ticker.id,
                        date=cursor,
                        open_price=round(open_price, 2),
                        high_price=round(high_price, 2),
                        low_price=round(low_price, 2),
                        close_price=round(current_price, 2),
                        volume=volume,
                    )
                )
                existing_dates.add(cursor.date())
            cursor += timedelta(days=1)

        if prices_to_add:
            db.add_all(prices_to_add)
            await db.commit()

        logger.info("Created %d mock price records for %s", len(prices_to_add), symbol)
        return len(prices_to_add)

    @staticmethod
    async def get_status(db: AsyncSession) -> Dict[str, Any]:
        """Return current ETL inventory and sync metadata."""
        tickers_count_res = await db.execute(select(func.count(Ticker.id)))
        prices_count_res = await db.execute(select(func.count(Price.id)))
        last_sync_res = await db.execute(select(func.max(Ticker.last_synced_at)))

        return {
            "source": settings.TICKER_API_SOURCE,
            "use_mock_data": settings.ETL_USE_MOCK_DATA,
            "tracked_tickers": int(tickers_count_res.scalar() or 0),
            "total_price_records": int(prices_count_res.scalar() or 0),
            "last_synced_at": last_sync_res.scalar_one_or_none(),
            "configured_tickers": settings.tickers_list,
        }
