import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_analytics_overview_allocation_and_performance(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test overview, sector/holding allocation, and historical performance endpoints."""
    # Execute a BUY and partial SELL so realized + unrealized PnL both appear
    await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "AAPL", "transaction_type": "BUY", "quantity": 10, "price": 180.0},
    )
    await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "JPM", "transaction_type": "BUY", "quantity": 5, "price": 200.0},
    )
    await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "AAPL", "transaction_type": "SELL", "quantity": 2, "price": 195.0},
    )

    overview_res = await client.get("/api/v1/analytics/overview", headers=auth_headers)
    assert overview_res.status_code == 200
    ov = overview_res.json()
    assert ov["holdings_count"] == 2
    assert ov["realized_pnl"] == 30.0
    assert ov["total_transactions"] == 3
    assert ov["best_performer"] is not None
    assert ov["worst_performer"] is not None
    assert ov["total_portfolio_value"] > ov["holdings_value"]

    alloc_res = await client.get("/api/v1/analytics/allocation", headers=auth_headers)
    assert alloc_res.status_code == 200
    alloc = alloc_res.json()
    sectors = {s["sector"] for s in alloc["by_sector"]}
    assert "Technology" in sectors
    assert "Financial Services" in sectors
    assert abs(sum(s["weight_pct"] for s in alloc["by_sector"]) - 100.0) < 0.2

    perf_res = await client.get("/api/v1/analytics/performance?days=30", headers=auth_headers)
    assert perf_res.status_code == 200
    perf = perf_res.json()
    assert len(perf["series"]) == 25
    assert perf["end_value"] >= perf["start_value"]
    assert perf["max_drawdown_pct"] >= 0.0
