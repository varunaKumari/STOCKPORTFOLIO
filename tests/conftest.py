"""
Shared Pytest fixtures and async database setup for StockPortfolio tests.
Uses TEST_DATABASE_URL if provided (e.g., PostgreSQL), otherwise defaults to
an in-memory async SQLite database with foreign keys enabled.
"""

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool, StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.database import Base, get_db, get_session_factory  # noqa: E402
from app.models.models import Price, Ticker  # noqa: E402
from app.services.auth import AuthService  # noqa: E402
from main import app as fastapi_app  # noqa: E402

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")

if TEST_DATABASE_URL.startswith("sqlite"):
    test_engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
else:
    test_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)

TestSessionLocal = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        yield session


fastapi_app.dependency_overrides[get_db] = override_get_db
fastapi_app.dependency_overrides[get_session_factory] = lambda: TestSessionLocal


@pytest.fixture(autouse=True)
async def setup_database():
    """Recreate database schema cleanly before each test."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a direct async DB session for service-level assertions."""
    async with TestSessionLocal() as session:
        yield session


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Provide an HTTPX AsyncClient wired to the FastAPI ASGI app."""
    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def test_user(db_session: AsyncSession):
    """Create a standard active StockPortfolio test user."""
    auth_service = AuthService(db_session)
    return await auth_service.create_user(
        email="investor@stockportfolio.com",
        password="TestPassword123!",
        full_name="Test Investor",
        cash_balance=100000.0,
    )


@pytest.fixture
async def auth_headers(test_user) -> dict:
    """Return Bearer Authorization headers for test_user."""
    token = AuthService.create_access_token(test_user.id, test_user.email)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def sample_tickers(db_session: AsyncSession):
    """Seed sample tracked tickers with 25 days of OHLCV price history."""
    tickers = [
        Ticker(
            symbol="AAPL",
            name="Apple Inc.",
            sector="Technology",
            industry="Consumer Electronics",
            currency="USD",
            exchange="NASDAQ",
            last_synced_at=datetime(2026, 12, 18, 12, 0, 0),
        ),
        Ticker(
            symbol="GOOGL",
            name="Alphabet Inc.",
            sector="Technology",
            industry="Internet Content & Information",
            currency="USD",
            exchange="NASDAQ",
            last_synced_at=datetime(2026, 12, 18, 12, 0, 0),
        ),
        Ticker(
            symbol="JPM",
            name="JPMorgan Chase & Co.",
            sector="Financial Services",
            industry="Banks - Diversified",
            currency="USD",
            exchange="NYSE",
            last_synced_at=datetime(2026, 12, 18, 12, 0, 0),
        ),
    ]
    db_session.add_all(tickers)
    await db_session.commit()
    for t in tickers:
        await db_session.refresh(t)

    now = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    base_prices = {"AAPL": 180.0, "GOOGL": 140.0, "JPM": 210.0}
    prices = []
    for ticker in tickers:
        base = base_prices[ticker.symbol]
        for day_offset in range(25, 0, -1):
            dt = now - timedelta(days=day_offset)
            close = round(base + (25 - day_offset) * 0.8, 2)
            prices.append(
                Price(
                    ticker_id=ticker.id,
                    date=dt,
                    open_price=round(close - 1.0, 2),
                    high_price=round(close + 1.5, 2),
                    low_price=round(close - 1.5, 2),
                    close_price=close,
                    volume=1_000_000 + day_offset * 10_000,
                )
            )
    db_session.add_all(prices)
    await db_session.commit()
    return tickers
