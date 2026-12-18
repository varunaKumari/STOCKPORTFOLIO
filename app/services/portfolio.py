import logging
import random
from typing import Any, Dict, List
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.exceptions import NotFoundError
from app.models.models import Portfolio, Ticker, Transaction, User
from app.services.market_helpers import compute_daily_change, get_latest_and_previous_prices

logger = logging.getLogger(__name__)


class PortfolioService:
    """Service layer for portfolio retrieval, valuation, cash management, and starter seeding."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_user_portfolio(self, user_id: int) -> Dict[str, Any]:
        """Return user's portfolio holdings enriched with market prices, cost basis, and P&L."""
        user_res = await self.db.execute(select(User).where(User.id == user_id))
        user = user_res.scalar_one_or_none()
        if not user:
            raise NotFoundError(f"User {user_id} not found")

        holdings = await self._load_holdings(user_id)

        # Generate deterministic starter portfolio only if user has no holdings and no trades yet
        if not holdings:
            tx_count_res = await self.db.execute(
                select(func.count(Transaction.id)).where(Transaction.user_id == user_id)
            )
            tx_count = int(tx_count_res.scalar() or 0)
            if tx_count == 0:
                await self._generate_portfolio(user_id)
                holdings = await self._load_holdings(user_id)

        if not holdings:
            return {
                "holdings": [],
                "cashBalance": round(float(user.cash_balance), 2),
                "holdingsValue": 0.0,
                "totalInvested": 0.0,
                "totalValue": 0.0,
                "totalUnrealizedPnl": 0.0,
                "totalUnrealizedPnlPct": 0.0,
                "dailyPnl": 0.0,
                "dailyPnlPct": 0.0,
            }

        ticker_ids = [h.ticker_id for h in holdings]
        prices_by_ticker = await get_latest_and_previous_prices(self.db, ticker_ids)

        raw_items: List[Dict[str, Any]] = []
        holdings_value = 0.0
        total_invested = 0.0
        total_daily_pnl = 0.0
        prev_holdings_value = 0.0

        for holding in holdings:
            ticker = holding.ticker
            ticker_prices = prices_by_ticker.get(ticker.id, {})
            latest_price = ticker_prices.get("latest")
            if not latest_price:
                continue

            prev_price = ticker_prices.get("previous")
            prev_close = float(prev_price.close_price) if prev_price else None
            latest_close = float(latest_price.close_price)

            daily_change, daily_change_pct = compute_daily_change(latest_close, prev_close)
            value = latest_close * holding.quantity
            avg_cost = float(holding.average_cost) if holding.average_cost > 0 else latest_close
            cost_basis = avg_cost * holding.quantity
            unrealized_pnl = value - cost_basis
            unrealized_pnl_pct = (unrealized_pnl / cost_basis * 100.0) if cost_basis > 0 else 0.0

            holdings_value += value
            total_invested += cost_basis
            total_daily_pnl += daily_change * holding.quantity
            prev_holdings_value += (prev_close if prev_close else latest_close) * holding.quantity

            raw_items.append(
                {
                    "ticker": ticker.symbol,
                    "name": ticker.name,
                    "sector": ticker.sector,
                    "qty": holding.quantity,
                    "averageCost": round(avg_cost, 2),
                    "price": round(latest_close, 2),
                    "dailyChangePct": daily_change_pct,
                    "value": round(value, 2),
                    "costBasis": round(cost_basis, 2),
                    "unrealizedPnl": round(unrealized_pnl, 2),
                    "unrealizedPnlPct": round(unrealized_pnl_pct, 2),
                    "weightPct": 0.0,
                }
            )

        for item in raw_items:
            item["weightPct"] = (
                round((item["value"] / holdings_value) * 100.0, 2)
                if holdings_value > 0
                else 0.0
            )

        raw_items.sort(key=lambda x: x["value"], reverse=True)

        total_unrealized = holdings_value - total_invested
        total_unrealized_pct = (
            (total_unrealized / total_invested) * 100.0 if total_invested > 0 else 0.0
        )
        daily_pnl_pct = (
            (total_daily_pnl / prev_holdings_value) * 100.0 if prev_holdings_value > 0 else 0.0
        )

        return {
            "holdings": raw_items,
            "cashBalance": round(float(user.cash_balance), 2),
            "holdingsValue": round(holdings_value, 2),
            "totalInvested": round(total_invested, 2),
            "totalValue": round(holdings_value, 2),
            "totalUnrealizedPnl": round(total_unrealized, 2),
            "totalUnrealizedPnlPct": round(total_unrealized_pct, 2),
            "dailyPnl": round(total_daily_pnl, 2),
            "dailyPnlPct": round(daily_pnl_pct, 2),
        }

    async def get_portfolio_summary(self, user_id: int) -> Dict[str, Any]:
        """Return concise financial summary including realized & unrealized P&L."""
        portfolio = await self.get_user_portfolio(user_id)
        realized_res = await self.db.execute(
            select(func.coalesce(func.sum(Transaction.realized_pnl), 0.0)).where(
                Transaction.user_id == user_id
            )
        )
        realized_pnl = float(realized_res.scalar() or 0.0)
        total_invested = portfolio["totalInvested"]
        total_return_pct = (
            ((portfolio["totalUnrealizedPnl"] + realized_pnl) / total_invested) * 100.0
            if total_invested > 0
            else 0.0
        )

        return {
            "holdingsCount": len(portfolio["holdings"]),
            "cashBalance": portfolio["cashBalance"],
            "holdingsValue": portfolio["holdingsValue"],
            "totalInvested": total_invested,
            "totalValue": round(portfolio["holdingsValue"] + portfolio["cashBalance"], 2),
            "unrealizedPnl": portfolio["totalUnrealizedPnl"],
            "realizedPnl": round(realized_pnl, 2),
            "totalReturnPct": round(total_return_pct, 2),
        }

    async def deposit_cash(self, user: User, amount: float) -> Dict[str, float]:
        """Deposit simulated USD cash into user's investment account."""
        user.cash_balance = round(float(user.cash_balance) + float(amount), 2)
        await self.db.commit()
        await self.db.refresh(user)
        return {
            "cashBalance": user.cash_balance,
            "depositedAmount": round(float(amount), 2),
        }

    async def _load_holdings(self, user_id: int) -> List[Portfolio]:
        result = await self.db.execute(
            select(Portfolio)
            .where(Portfolio.user_id == user_id)
            .options(joinedload(Portfolio.ticker))
        )
        return list(result.scalars().all())

    async def _generate_portfolio(self, user_id: int) -> None:
        """Generate a deterministic starter portfolio using a local PRNG seeded by user_id."""
        result = await self.db.execute(select(Ticker).order_by(Ticker.symbol))
        tickers = list(result.scalars().all())
        if not tickers:
            logger.warning("No tickers available to generate starter portfolio")
            return

        rng = random.Random(user_id)
        num_holdings = rng.randint(1, len(tickers)) if len(tickers) < 3 else rng.randint(3, min(7, len(tickers)))
        selected_tickers = rng.sample(tickers, num_holdings)

        prices_by_ticker = await get_latest_and_previous_prices(
            self.db, [t.id for t in selected_tickers]
        )

        for ticker in selected_tickers:
            quantity = rng.randint(5, 50)
            latest_row = prices_by_ticker.get(ticker.id, {}).get("latest")
            base_cost = float(latest_row.close_price) if latest_row else 100.0
            avg_cost = round(base_cost * rng.uniform(0.92, 1.04), 2)

            self.db.add(
                Portfolio(
                    user_id=user_id,
                    ticker_id=ticker.id,
                    quantity=quantity,
                    average_cost=avg_cost,
                )
            )

        await self.db.commit()
        logger.info(
            "Generated deterministic starter portfolio for user %s with %d holdings",
            user_id,
            num_holdings,
        )
