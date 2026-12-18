import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_get_portfolio_structure_and_consistency(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test portfolio endpoint returns deterministic enriched holdings and valuations."""
    res1 = await client.get("/api/v1/portfolio", headers=auth_headers)
    assert res1.status_code == 200
    data1 = res1.json()

    assert "holdings" in data1
    assert "totalValue" in data1
    assert "cashBalance" in data1
    assert "totalUnrealizedPnl" in data1
    assert len(data1["holdings"]) > 0

    holding = data1["holdings"][0]
    for field in (
        "ticker",
        "name",
        "qty",
        "averageCost",
        "price",
        "dailyChangePct",
        "value",
        "costBasis",
        "unrealizedPnl",
        "weightPct",
    ):
        assert field in holding

    calculated_total = sum(h["value"] for h in data1["holdings"])
    assert abs(data1["totalValue"] - calculated_total) < 0.05

    # Consistency across requests
    res2 = await client.get("/api/v1/portfolio", headers=auth_headers)
    assert res2.status_code == 200
    data2 = res2.json()
    assert {h["ticker"]: h["qty"] for h in data1["holdings"]} == {
        h["ticker"]: h["qty"] for h in data2["holdings"]
    }


@pytest.mark.asyncio
async def test_portfolio_summary_and_cash_deposit(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test portfolio summary and cash deposit endpoints."""
    dep_res = await client.post(
        "/api/v1/portfolio/deposit",
        headers=auth_headers,
        json={"amount": 5000.0},
    )
    assert dep_res.status_code == 200
    assert dep_res.json()["cashBalance"] == 105000.0
    assert dep_res.json()["depositedAmount"] == 5000.0

    sum_res = await client.get("/api/v1/portfolio/summary", headers=auth_headers)
    assert sum_res.status_code == 200
    summary = sum_res.json()
    assert summary["cashBalance"] == 105000.0
    assert summary["holdingsCount"] > 0
    assert summary["totalValue"] >= summary["cashBalance"]


@pytest.mark.asyncio
async def test_portfolio_requires_auth(client: AsyncClient):
    """Test unauthenticated portfolio access is rejected."""
    res = await client.get("/api/v1/portfolio")
    assert res.status_code == 403
