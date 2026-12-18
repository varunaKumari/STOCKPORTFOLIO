import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_and_filter_stocks(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test listing, searching, and sector-filtering stocks."""
    res = await client.get("/api/v1/stocks", headers=auth_headers)
    assert res.status_code == 200
    stocks = res.json()
    assert len(stocks) == 3
    assert [s["symbol"] for s in stocks] == ["AAPL", "GOOGL", "JPM"]

    search_res = await client.get("/api/v1/stocks?search=apple", headers=auth_headers)
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1
    assert search_res.json()[0]["symbol"] == "AAPL"

    sector_res = await client.get(
        "/api/v1/stocks?sector=Financial%20Services", headers=auth_headers
    )
    assert sector_res.status_code == 200
    assert [s["symbol"] for s in sector_res.json()] == ["JPM"]


@pytest.mark.asyncio
async def test_stock_detail_and_history(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test stock detail indicators (SMAs) and historical OHLCV bars."""
    detail_res = await client.get("/api/v1/stocks/aapl", headers=auth_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["symbol"] == "AAPL"
    assert detail["price_records_count"] == 25
    assert detail["sma_7"] is not None
    assert detail["sma_20"] is not None
    assert detail["daily_change"] > 0

    hist_res = await client.get("/api/v1/stocks/AAPL/history?days=30", headers=auth_headers)
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert hist["symbol"] == "AAPL"
    assert hist["count"] == 25
    assert hist["period_return_pct"] > 0
    assert len(hist["prices"]) == 25

    missing_res = await client.get("/api/v1/stocks/UNKNOWN", headers=auth_headers)
    assert missing_res.status_code == 404
