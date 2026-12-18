from datetime import datetime
from unittest.mock import patch

import pandas as pd
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.models.models import Price, Ticker
from app.services.etl import ETLService
from tests.conftest import TestSessionLocal


@pytest.mark.asyncio
async def test_etl_mock_ingestion_and_idempotency(db_session):
    """Test mock ETL creates tickers & prices and avoids duplicate rows on re-run."""
    etl = ETLService(use_mock_data=True, session_factory=TestSessionLocal)
    summary1 = await etl.run_etl(symbols=["AAPL", "MSFT"])
    assert summary1["succeeded"] == 2
    assert summary1["failed"] == 0
    assert summary1["records_added"] > 0

    count1 = (await db_session.execute(select(func.count(Price.id)))).scalar()
    assert count1 > 0

    # Re-running ETL should be idempotent (0 new records added for existing dates)
    summary2 = await etl.run_etl(symbols=["AAPL", "MSFT"])
    assert summary2["succeeded"] == 2
    assert summary2["records_added"] == 0


@pytest.mark.asyncio
async def test_etl_yfinance_incremental_with_mocked_client(db_session):
    """Test Yahoo Finance ETL path with mocked yfinance output and incremental sync."""
    dates = pd.to_datetime(["2026-12-15", "2026-12-16"])
    mock_hist = pd.DataFrame(
        {
            "Open": [150.0, 152.0],
            "High": [153.0, 155.0],
            "Low": [149.0, 151.0],
            "Close": [152.0, 154.0],
            "Volume": [10_000_000, 12_000_000],
        },
        index=dates,
    )
    mock_info = {
        "longName": "NVIDIA Corporation",
        "sector": "Technology",
        "industry": "Semiconductors",
        "currency": "USD",
        "exchange": "NASDAQ",
    }

    etl = ETLService(use_mock_data=False, session_factory=TestSessionLocal)
    with patch.object(ETLService, "_sync_fetch_yfinance", return_value=(mock_info, mock_hist)):
        res = await etl.run_etl(symbols=["NVDA"])

    assert res["succeeded"] == 1
    assert res["records_added"] == 2

    ticker = (
        await db_session.execute(select(Ticker).where(Ticker.symbol == "NVDA"))
    ).scalar_one()
    assert ticker.name == "NVIDIA Corporation"
    assert ticker.sector == "Technology"


@pytest.mark.asyncio
async def test_etl_endpoints_status_and_refresh(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test GET /api/v1/etl/status and POST /api/v1/etl/refresh."""
    status_res = await client.get("/api/v1/etl/status", headers=auth_headers)
    assert status_res.status_code == 200
    data = status_res.json()
    assert data["tracked_tickers"] == 3
    assert data["total_price_records"] == 75

    refresh_res = await client.post(
        "/api/v1/etl/refresh",
        headers=auth_headers,
        json={"symbols": ["TSLA"], "use_mock_data": True},
    )
    assert refresh_res.status_code == 200
    r_data = refresh_res.json()
    assert r_data["succeeded"] == 1
    assert r_data["records_added"] > 0


@pytest.mark.asyncio
async def test_etl_rate_limit_fallback_to_mock(db_session):
    """Test ETL gracefully falls back to mock data on Yahoo Finance 429 rate limits."""
    etl = ETLService(use_mock_data=False, session_factory=TestSessionLocal)
    with patch.object(
        ETLService,
        "_sync_fetch_yfinance",
        side_effect=RuntimeError("429 Too Many Requests"),
    ):
        res = await etl.run_etl(symbols=["META"])

    assert res["succeeded"] == 1
    assert res["failed"] == 0
    assert res["records_added"] > 0
    ticker = (
        await db_session.execute(select(Ticker).where(Ticker.symbol == "META"))
    ).scalar_one()
    assert ticker.name == "Meta Platforms, Inc."
