import math
from datetime import datetime, timedelta
from typing import Any, Dict, List
from sqlalchemy import asc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import utc_now
from app.models.models import Portfolio, Price, Transaction
from app.services.portfolio import PortfolioService


class AnalyticsService:
    """Service layer for portfolio performance, risk, and allocation analytics."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_overview(self, user_id: int) -> Dict[str, Any]:
        """Compute high-level investment analytics for the authenticated user."""
        portfolio_service = PortfolioService(self.db)
        portfolio = await portfolio_service.get_user_portfolio(user_id)

        realized_res = await self.db.execute(
            select(func.coalesce(func.sum(Transaction.realized_pnl), 0.0)).where(
                Transaction.user_id == user_id
            )
        )
        realized_pnl = round(float(realized_res.scalar() or 0.0), 2)

        tx_count_res = await self.db.execute(
            select(func.count(Transaction.id)).where(Transaction.user_id == user_id)
        )
        tx_count = int(tx_count_res.scalar() or 0)

        holdings = portfolio["holdings"]
        holdings_value = portfolio["holdingsValue"]
        cash_balance = portfolio["cashBalance"]
        total_cost_basis = portfolio["totalInvested"]
        unrealized_pnl = portfolio["totalUnrealizedPnl"]
        unrealized_pnl_pct = portfolio["totalUnrealizedPnlPct"]

        best_performer = None
        worst_performer = None
        top_weight = 0.0

        if holdings:
            top_weight = max(h["weightPct"] for h in holdings)
            sorted_by_pnl = sorted(holdings, key=lambda h: h["unrealizedPnlPct"], reverse=True)
            best = sorted_by_pnl[0]
            worst = sorted_by_pnl[-1]
            best_performer = {
                "symbol": best["ticker"],
                "name": best["name"],
                "unrealized_pnl": best["unrealizedPnl"],
                "unrealized_pnl_pct": best["unrealizedPnlPct"],
                "market_value": best["value"],
            }
            worst_performer = {
                "symbol": worst["ticker"],
                "name": worst["name"],
                "unrealized_pnl": worst["unrealizedPnl"],
                "unrealized_pnl_pct": worst["unrealizedPnlPct"],
                "market_value": worst["value"],
            }

        perf = await self.get_performance(user_id, days=30)
        daily_returns = [
            p["daily_return_pct"] / 100.0
            for p in perf["series"][1:]
        ]
        ann_vol = 0.0
        if len(daily_returns) >= 2:
            mean_r = sum(daily_returns) / len(daily_returns)
            var = sum((r - mean_r) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
            ann_vol = round(math.sqrt(var) * math.sqrt(252) * 100.0, 2)

        return {
            "total_portfolio_value": round(holdings_value + cash_balance, 2),
            "holdings_value": holdings_value,
            "cash_balance": cash_balance,
            "total_cost_basis": total_cost_basis,
            "unrealized_pnl": unrealized_pnl,
            "unrealized_pnl_pct": unrealized_pnl_pct,
            "realized_pnl": realized_pnl,
            "total_pnl": round(unrealized_pnl + realized_pnl, 2),
            "total_transactions": tx_count,
            "holdings_count": len(holdings),
            "top_holding_weight_pct": round(top_weight, 2),
            "estimated_annualized_volatility_pct": ann_vol,
            "best_performer": best_performer,
            "worst_performer": worst_performer,
        }

    async def get_allocation(self, user_id: int) -> Dict[str, Any]:
        """Return portfolio allocation grouped by sector and by individual holding."""
        portfolio_service = PortfolioService(self.db)
        portfolio = await portfolio_service.get_user_portfolio(user_id)
        holdings = portfolio["holdings"]
        total_holdings_value = portfolio["holdingsValue"]

        sector_buckets: Dict[str, Dict[str, Any]] = {}
        by_holding: List[Dict[str, Any]] = []

        for h in holdings:
            sector_name = h["sector"] or "Unknown"
            bucket = sector_buckets.setdefault(
                sector_name,
                {
                    "sector": sector_name,
                    "market_value": 0.0,
                    "cost_basis": 0.0,
                    "weight_pct": 0.0,
                    "holdings_count": 0,
                    "unrealized_pnl": 0.0,
                },
            )
            bucket["market_value"] += h["value"]
            bucket["cost_basis"] += h["costBasis"]
            bucket["holdings_count"] += 1
            bucket["unrealized_pnl"] += h["unrealizedPnl"]

            by_holding.append(
                {
                    "symbol": h["ticker"],
                    "name": h["name"],
                    "sector": h["sector"],
                    "market_value": h["value"],
                    "weight_pct": h["weightPct"],
                }
            )

        by_sector: List[Dict[str, Any]] = []
        for bucket in sector_buckets.values():
            mv = round(bucket["market_value"], 2)
            by_sector.append(
                {
                    "sector": bucket["sector"],
                    "market_value": mv,
                    "cost_basis": round(bucket["cost_basis"], 2),
                    "weight_pct": round((mv / total_holdings_value) * 100.0, 2)
                    if total_holdings_value > 0
                    else 0.0,
                    "holdings_count": bucket["holdings_count"],
                    "unrealized_pnl": round(bucket["unrealized_pnl"], 2),
                }
            )

        by_sector.sort(key=lambda s: s["market_value"], reverse=True)
        return {
            "total_holdings_value": total_holdings_value,
            "by_sector": by_sector,
            "by_holding": by_holding,
        }

    async def get_performance(self, user_id: int, days: int = 30) -> Dict[str, Any]:
        """Reconstruct portfolio holdings equity curve and max drawdown over N days."""
        # Ensure starter portfolio exists if new user
        portfolio_service = PortfolioService(self.db)
        await portfolio_service.get_user_portfolio(user_id)

        holdings_res = await self.db.execute(
            select(Portfolio)
            .where(Portfolio.user_id == user_id)
            .options(joinedload(Portfolio.ticker))
        )
        holdings = list(holdings_res.scalars().all())
        if not holdings:
            return {
                "days": days,
                "start_value": 0.0,
                "end_value": 0.0,
                "total_return_pct": 0.0,
                "max_drawdown_pct": 0.0,
                "series": [],
            }

        ticker_ids = [h.ticker_id for h in holdings]
        qty_by_ticker = {h.ticker_id: h.quantity for h in holdings}
        cutoff = utc_now() - timedelta(days=days)

        prices_res = await self.db.execute(
            select(Price)
            .where(Price.ticker_id.in_(ticker_ids), Price.date >= cutoff)
            .order_by(asc(Price.date))
        )
        price_rows = list(prices_res.scalars().all())
        if not price_rows:
            return {
                "days": days,
                "start_value": 0.0,
                "end_value": 0.0,
                "total_return_pct": 0.0,
                "max_drawdown_pct": 0.0,
                "series": [],
            }

        # Group available prices by normalized date and carry forward missing ticker quotes
        dates_sorted = sorted({p.date for p in price_rows})
        price_lookup: Dict[datetime, Dict[int, float]] = {}
        for p in price_rows:
            price_lookup.setdefault(p.date, {})[p.ticker_id] = float(p.close_price)

        last_known: Dict[int, float] = {}
        series: List[Dict[str, Any]] = []
        peak_value = 0.0
        max_drawdown_pct = 0.0
        start_value = 0.0
        prev_value = 0.0

        for dt in dates_sorted:
            day_prices = price_lookup.get(dt, {})
            last_known.update(day_prices)

            day_total = sum(
                qty_by_ticker[tid] * last_known[tid]
                for tid in ticker_ids
                if tid in last_known
            )
            if day_total <= 0:
                continue

            if start_value == 0.0:
                start_value = day_total
                prev_value = day_total
                peak_value = day_total

            daily_return_pct = (
                ((day_total - prev_value) / prev_value) * 100.0
                if prev_value > 0
                else 0.0
            )
            cumulative_return_pct = (
                ((day_total - start_value) / start_value) * 100.0
                if start_value > 0
                else 0.0
            )
            if day_total > peak_value:
                peak_value = day_total
            if peak_value > 0:
                drawdown = ((day_total - peak_value) / peak_value) * 100.0
                if drawdown < max_drawdown_pct:
                    max_drawdown_pct = drawdown

            series.append(
                {
                    "date": dt,
                    "holdings_value": round(day_total, 2),
                    "daily_return_pct": round(daily_return_pct, 2),
                    "cumulative_return_pct": round(cumulative_return_pct, 2),
                }
            )
            prev_value = day_total

        end_value = series[-1]["holdings_value"] if series else 0.0
        total_return_pct = series[-1]["cumulative_return_pct"] if series else 0.0

        return {
            "days": days,
            "start_value": round(start_value, 2),
            "end_value": round(end_value, 2),
            "total_return_pct": round(total_return_pct, 2),
            "max_drawdown_pct": round(abs(max_drawdown_pct), 2),
            "series": series,
        }
