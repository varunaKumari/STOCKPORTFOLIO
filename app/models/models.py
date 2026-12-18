from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base, utc_now


class User(Base):
    """Registered StockPortfolio investor account."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    cash_balance = Column(Float, default=100000.0, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    portfolios = relationship(
        "Portfolio", back_populates="user", cascade="all, delete-orphan"
    )
    transactions = relationship(
        "Transaction", back_populates="user", cascade="all, delete-orphan"
    )
    watchlists = relationship(
        "Watchlist", back_populates="user", cascade="all, delete-orphan"
    )


class Ticker(Base):
    """Tracked publicly traded equity ticker metadata."""

    __tablename__ = "tickers"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(20), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False)
    sector = Column(String(120), nullable=True)
    industry = Column(String(120), nullable=True)
    currency = Column(String(16), default="USD", nullable=False)
    exchange = Column(String(64), nullable=True)
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    prices = relationship(
        "Price", back_populates="ticker", cascade="all, delete-orphan"
    )
    portfolios = relationship(
        "Portfolio", back_populates="ticker", cascade="all, delete-orphan"
    )
    transactions = relationship(
        "Transaction", back_populates="ticker", cascade="all, delete-orphan"
    )
    watchlists = relationship(
        "Watchlist", back_populates="ticker", cascade="all, delete-orphan"
    )


class Price(Base):
    """Historical daily OHLCV market price record for a ticker."""

    __tablename__ = "prices"

    id = Column(Integer, primary_key=True, index=True)
    ticker_id = Column(
        Integer, ForeignKey("tickers.id", ondelete="CASCADE"), nullable=False
    )
    date = Column(DateTime, index=True, nullable=False)
    open_price = Column(Float, nullable=True)
    high_price = Column(Float, nullable=True)
    low_price = Column(Float, nullable=True)
    close_price = Column(Float, nullable=False)
    volume = Column(BigInteger, nullable=True)

    ticker = relationship("Ticker", back_populates="prices")

    __table_args__ = (
        UniqueConstraint("ticker_id", "date", name="uq_ticker_date"),
        Index("idx_ticker_date", "ticker_id", "date"),
    )


class Portfolio(Base):
    """Current stock holding for a user."""

    __tablename__ = "portfolios"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    ticker_id = Column(
        Integer, ForeignKey("tickers.id", ondelete="CASCADE"), nullable=False
    )
    quantity = Column(Integer, nullable=False)
    average_cost = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="portfolios")
    ticker = relationship("Ticker", back_populates="portfolios")

    __table_args__ = (
        Index("idx_user_ticker", "user_id", "ticker_id", unique=True),
    )


class Transaction(Base):
    """Immutable simulated buy/sell order execution record."""

    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    ticker_id = Column(
        Integer, ForeignKey("tickers.id", ondelete="CASCADE"), nullable=False
    )
    transaction_type = Column(String(10), nullable=False)  # BUY or SELL
    quantity = Column(Integer, nullable=False)
    price = Column(Float, nullable=False)
    total_amount = Column(Float, nullable=False)
    realized_pnl = Column(Float, nullable=True)
    notes = Column(String(500), nullable=True)
    executed_at = Column(DateTime, default=utc_now, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="transactions")
    ticker = relationship("Ticker", back_populates="transactions")

    __table_args__ = (
        Index("idx_tx_user_executed", "user_id", "executed_at"),
        Index("idx_tx_user_ticker", "user_id", "ticker_id"),
    )


class Watchlist(Base):
    """User-tracked stock watchlist entry with optional target price."""

    __tablename__ = "watchlists"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    ticker_id = Column(
        Integer, ForeignKey("tickers.id", ondelete="CASCADE"), nullable=False
    )
    target_price = Column(Float, nullable=True)
    notes = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="watchlists")
    ticker = relationship("Ticker", back_populates="watchlists")

    __table_args__ = (
        UniqueConstraint("user_id", "ticker_id", name="uq_watchlist_user_ticker"),
    )
