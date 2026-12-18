from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.exceptions import ConflictError, NotFoundError
from app.models.models import Ticker, Watchlist
from app.services.market_helpers import compute_daily_change, get_latest_and_previous_prices


class WatchlistService:
    """Service layer for managing user stock watchlists."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_watchlist(self, user_id: int) -> Dict[str, Any]:
        """Return user's watched stocks enriched with live prices and target price delta."""
        res = await self.db.execute(
            select(Watchlist)
            .where(Watchlist.user_id == user_id)
            .options(joinedload(Watchlist.ticker))
            .order_by(Watchlist.created_at.desc())
        )
        entries = list(res.scalars().all())
        if not entries:
            return {"items": [], "total": 0}

        prices_map = await get_latest_and_previous_prices(
            self.db, [e.ticker_id for e in entries]
        )

        items: List[Dict[str, Any]] = [
            self._serialize_entry(entry, prices_map.get(entry.ticker_id, {}))
            for entry in entries
        ]
        return {"items": items, "total": len(items)}

    async def add_to_watchlist(
        self,
        user_id: int,
        symbol: str,
        target_price: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Add a tracked ticker to the user's watchlist."""
        clean_symbol = symbol.strip().upper()
        ticker_res = await self.db.execute(
            select(Ticker).where(Ticker.symbol == clean_symbol)
        )
        ticker = ticker_res.scalar_one_or_none()
        if not ticker:
            raise NotFoundError(f"Ticker '{clean_symbol}' not found")

        existing_res = await self.db.execute(
            select(Watchlist).where(
                Watchlist.user_id == user_id,
                Watchlist.ticker_id == ticker.id,
            )
        )
        if existing_res.scalar_one_or_none():
            raise ConflictError(f"'{clean_symbol}' is already in your watchlist")

        entry = Watchlist(
            user_id=user_id,
            ticker_id=ticker.id,
            target_price=round(target_price, 2) if target_price is not None else None,
            notes=notes,
        )
        self.db.add(entry)
        await self.db.commit()
        await self.db.refresh(entry)
        entry.ticker = ticker

        prices_map = await get_latest_and_previous_prices(self.db, [ticker.id])
        return self._serialize_entry(entry, prices_map.get(ticker.id, {}))

    async def update_watchlist_item(
        self,
        user_id: int,
        symbol: str,
        target_price: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update target price or notes for a watchlist entry."""
        entry = await self._get_user_entry(user_id, symbol)
        if target_price is not None:
            entry.target_price = round(target_price, 2)
        if notes is not None:
            entry.notes = notes

        await self.db.commit()
        await self.db.refresh(entry)
        prices_map = await get_latest_and_previous_prices(self.db, [entry.ticker_id])
        return self._serialize_entry(entry, prices_map.get(entry.ticker_id, {}))

    async def remove_from_watchlist(self, user_id: int, symbol: str) -> None:
        """Delete a ticker from the user's watchlist."""
        entry = await self._get_user_entry(user_id, symbol)
        await self.db.delete(entry)
        await self.db.commit()

    async def _get_user_entry(self, user_id: int, symbol: str) -> Watchlist:
        clean_symbol = symbol.strip().upper()
        ticker_res = await self.db.execute(
            select(Ticker).where(Ticker.symbol == clean_symbol)
        )
        ticker = ticker_res.scalar_one_or_none()
        if not ticker:
            raise NotFoundError(f"Ticker '{clean_symbol}' not found")

        res = await self.db.execute(
            select(Watchlist)
            .where(Watchlist.user_id == user_id, Watchlist.ticker_id == ticker.id)
            .options(joinedload(Watchlist.ticker))
        )
        entry = res.scalar_one_or_none()
        if not entry:
            raise NotFoundError(f"'{clean_symbol}' is not in your watchlist")
        return entry

    @staticmethod
    def _serialize_entry(entry: Watchlist, price_pair: Dict[str, Any]) -> Dict[str, Any]:
        latest = price_pair.get("latest")
        prev = price_pair.get("previous")
        current_price = round(float(latest.close_price), 2) if latest else None
        _, change_pct = (
            compute_daily_change(
                float(latest.close_price),
                float(prev.close_price) if prev else None,
            )
            if latest
            else (0.0, 0.0)
        )
        distance_pct: Optional[float] = None
        if current_price and current_price > 0 and entry.target_price is not None:
            distance_pct = round(
                ((float(entry.target_price) - current_price) / current_price) * 100.0, 2
            )

        return {
            "id": entry.id,
            "symbol": entry.ticker.symbol,
            "name": entry.ticker.name,
            "sector": entry.ticker.sector,
            "current_price": current_price,
            "daily_change_pct": change_pct,
            "target_price": entry.target_price,
            "distance_to_target_pct": distance_pct,
            "notes": entry.notes,
            "created_at": entry.created_at,
        }
