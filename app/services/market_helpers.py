from typing import Any, Dict, Sequence, Tuple
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import Price


async def get_latest_and_previous_prices(
    db: AsyncSession,
    ticker_ids: Sequence[int],
) -> Dict[int, Dict[str, Any]]:
    """Fetch latest and previous close price rows for multiple tickers in one query."""
    if not ticker_ids:
        return {}

    ranked = (
        select(
            Price.ticker_id.label("ticker_id"),
            Price.date.label("date"),
            Price.open_price.label("open_price"),
            Price.high_price.label("high_price"),
            Price.low_price.label("low_price"),
            Price.close_price.label("close_price"),
            Price.volume.label("volume"),
            func.row_number()
            .over(partition_by=Price.ticker_id, order_by=Price.date.desc())
            .label("row_num"),
        )
        .where(Price.ticker_id.in_(list(ticker_ids)))
        .subquery()
    )

    result = await db.execute(select(ranked).where(ranked.c.row_num.in_([1, 2])))
    prices_by_ticker: Dict[int, Dict[str, Any]] = {}
    for row in result.all():
        entry = prices_by_ticker.setdefault(row.ticker_id, {})
        if row.row_num == 1:
            entry["latest"] = row
        elif row.row_num == 2:
            entry["previous"] = row
    return prices_by_ticker


def compute_daily_change(
    latest_close: float,
    previous_close: float | None,
) -> Tuple[float, float]:
    """Compute absolute and percentage daily change safely."""
    if previous_close and previous_close > 0:
        change = latest_close - previous_close
        change_pct = (change / previous_close) * 100.0
        return round(change, 2), round(change_pct, 2)
    return 0.0, 0.0
