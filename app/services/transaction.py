import logging
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import utc_now
from app.core.exceptions import (
    AppException,
    InsufficientFundsError,
    InsufficientSharesError,
    NotFoundError,
)
from app.models.models import Portfolio, Ticker, Transaction, User
from app.services.market_helpers import get_latest_and_previous_prices

logger = logging.getLogger(__name__)


class TransactionService:
    """Service layer for simulated BUY/SELL transactions and position accounting."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def execute_transaction(
        self,
        user: User,
        symbol: str,
        transaction_type: str,
        quantity: int,
        price: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute an atomic BUY or SELL order and update user cash & portfolio holdings."""
        clean_symbol = symbol.strip().upper()
        tx_type = transaction_type.strip().upper()

        ticker_res = await self.db.execute(
            select(Ticker).where(Ticker.symbol == clean_symbol)
        )
        ticker = ticker_res.scalar_one_or_none()
        if not ticker:
            raise NotFoundError(f"Ticker '{clean_symbol}' not found in tracked stocks")

        if price is None:
            latest_map = await get_latest_and_previous_prices(self.db, [ticker.id])
            latest_row = latest_map.get(ticker.id, {}).get("latest")
            if not latest_row:
                raise AppException(
                    f"No market price available for '{clean_symbol}'. Run ETL sync or specify a price."
                )
            exec_price = float(latest_row.close_price)
        else:
            exec_price = float(price)

        total_amount = round(exec_price * quantity, 2)

        holding_res = await self.db.execute(
            select(Portfolio).where(
                Portfolio.user_id == user.id,
                Portfolio.ticker_id == ticker.id,
            )
        )
        holding = holding_res.scalar_one_or_none()
        realized_pnl: Optional[float] = None

        if tx_type == "BUY":
            if float(user.cash_balance) < total_amount:
                raise InsufficientFundsError(
                    f"Insufficient cash balance (${user.cash_balance:.2f}) for BUY order of ${total_amount:.2f}"
                )
            user.cash_balance = round(float(user.cash_balance) - total_amount, 2)

            if holding:
                total_shares = holding.quantity + quantity
                weighted_cost = (
                    (holding.quantity * float(holding.average_cost))
                    + (quantity * exec_price)
                ) / total_shares
                holding.quantity = total_shares
                holding.average_cost = round(weighted_cost, 4)
            else:
                holding = Portfolio(
                    user_id=user.id,
                    ticker_id=ticker.id,
                    quantity=quantity,
                    average_cost=round(exec_price, 4),
                )
                self.db.add(holding)

        elif tx_type == "SELL":
            if not holding or holding.quantity < quantity:
                available = holding.quantity if holding else 0
                raise InsufficientSharesError(
                    f"Insufficient shares of '{clean_symbol}': requested {quantity}, owned {available}"
                )

            realized_pnl = round((exec_price - float(holding.average_cost)) * quantity, 2)
            user.cash_balance = round(float(user.cash_balance) + total_amount, 2)

            remaining = holding.quantity - quantity
            if remaining == 0:
                await self.db.delete(holding)
            else:
                holding.quantity = remaining
        else:
            raise AppException(f"Unsupported transaction type: {transaction_type}")

        tx = Transaction(
            user_id=user.id,
            ticker_id=ticker.id,
            transaction_type=tx_type,
            quantity=quantity,
            price=round(exec_price, 4),
            total_amount=total_amount,
            realized_pnl=realized_pnl,
            notes=notes,
            executed_at=utc_now(),
        )
        self.db.add(tx)
        await self.db.commit()
        await self.db.refresh(tx)
        await self.db.refresh(user)

        logger.info(
            "User %s executed %s %d %s @ %.2f (total $%.2f)",
            user.email,
            tx_type,
            quantity,
            clean_symbol,
            exec_price,
            total_amount,
        )

        return {
            "id": tx.id,
            "symbol": ticker.symbol,
            "name": ticker.name,
            "transaction_type": tx.transaction_type,
            "quantity": tx.quantity,
            "price": round(tx.price, 2),
            "total_amount": round(tx.total_amount, 2),
            "realized_pnl": tx.realized_pnl,
            "notes": tx.notes,
            "executed_at": tx.executed_at,
            "cash_balance_after": round(float(user.cash_balance), 2),
        }

    async def list_transactions(
        self,
        user_id: int,
        symbol: Optional[str] = None,
        transaction_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """List user's transactions with optional symbol/type filtering and pagination."""
        base_query = (
            select(Transaction)
            .where(Transaction.user_id == user_id)
            .options(joinedload(Transaction.ticker))
        )
        count_query = select(func.count(Transaction.id)).where(Transaction.user_id == user_id)

        if symbol:
            clean_sym = symbol.strip().upper()
            ticker_res = await self.db.execute(select(Ticker.id).where(Ticker.symbol == clean_sym))
            ticker_id = ticker_res.scalar_one_or_none()
            if ticker_id is None:
                return {"items": [], "total": 0, "limit": limit, "offset": offset}
            base_query = base_query.where(Transaction.ticker_id == ticker_id)
            count_query = count_query.where(Transaction.ticker_id == ticker_id)

        if transaction_type:
            tx_type = transaction_type.strip().upper()
            base_query = base_query.where(Transaction.transaction_type == tx_type)
            count_query = count_query.where(Transaction.transaction_type == tx_type)

        total_res = await self.db.execute(count_query)
        total = int(total_res.scalar() or 0)

        rows_res = await self.db.execute(
            base_query.order_by(desc(Transaction.executed_at), desc(Transaction.id))
            .limit(limit)
            .offset(offset)
        )
        rows = rows_res.scalars().all()

        items: List[Dict[str, Any]] = [
            {
                "id": tx.id,
                "symbol": tx.ticker.symbol,
                "name": tx.ticker.name,
                "transaction_type": tx.transaction_type,
                "quantity": tx.quantity,
                "price": round(float(tx.price), 2),
                "total_amount": round(float(tx.total_amount), 2),
                "realized_pnl": tx.realized_pnl,
                "notes": tx.notes,
                "executed_at": tx.executed_at,
                "cash_balance_after": None,
            }
            for tx in rows
        ]
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    async def get_transaction(self, user_id: int, transaction_id: int) -> Dict[str, Any]:
        """Get a single transaction belonging to the user."""
        result = await self.db.execute(
            select(Transaction)
            .where(Transaction.id == transaction_id, Transaction.user_id == user_id)
            .options(joinedload(Transaction.ticker))
        )
        tx = result.scalar_one_or_none()
        if not tx:
            raise NotFoundError(f"Transaction {transaction_id} not found")

        return {
            "id": tx.id,
            "symbol": tx.ticker.symbol,
            "name": tx.ticker.name,
            "transaction_type": tx.transaction_type,
            "quantity": tx.quantity,
            "price": round(float(tx.price), 2),
            "total_amount": round(float(tx.total_amount), 2),
            "realized_pnl": tx.realized_pnl,
            "notes": tx.notes,
            "executed_at": tx.executed_at,
            "cash_balance_after": None,
        }
