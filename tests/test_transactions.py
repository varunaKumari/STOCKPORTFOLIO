import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_buy_and_sell_transaction_lifecycle(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test simulated BUY, weighted average cost, SELL, realized P&L, and history."""
    # Buy 10 shares of AAPL at explicit price 190.00
    buy1 = await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={
            "symbol": "AAPL",
            "transaction_type": "BUY",
            "quantity": 10,
            "price": 190.0,
            "notes": "Initial position",
        },
    )
    assert buy1.status_code == 201
    b1 = buy1.json()
    assert b1["symbol"] == "AAPL"
    assert b1["total_amount"] == 1900.0
    assert b1["cash_balance_after"] == 98100.0

    # Buy 10 more shares at 210.00 -> weighted avg cost = 200.00
    buy2 = await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={
            "symbol": "AAPL",
            "transaction_type": "BUY",
            "quantity": 10,
            "price": 210.0,
        },
    )
    assert buy2.status_code == 201
    assert buy2.json()["cash_balance_after"] == 96000.0

    # Sell 5 shares at 220.00 -> realized PnL = (220 - 200) * 5 = +100.00
    sell1 = await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={
            "symbol": "AAPL",
            "transaction_type": "SELL",
            "quantity": 5,
            "price": 220.0,
        },
    )
    assert sell1.status_code == 201
    s1 = sell1.json()
    assert s1["realized_pnl"] == 100.0
    assert s1["cash_balance_after"] == 97100.0

    # List transactions and fetch single transaction
    list_res = await client.get("/api/v1/transactions?symbol=AAPL", headers=auth_headers)
    assert list_res.status_code == 200
    tx_list = list_res.json()
    assert tx_list["total"] == 3
    assert len(tx_list["items"]) == 3

    tx_id = tx_list["items"][0]["id"]
    detail_res = await client.get(f"/api/v1/transactions/{tx_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == tx_id


@pytest.mark.asyncio
async def test_transaction_validation_errors(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test insufficient funds, insufficient shares, and unknown symbol errors."""
    # Sell without holding
    no_shares = await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "JPM", "transaction_type": "SELL", "quantity": 5},
    )
    assert no_shares.status_code == 400
    assert no_shares.json()["error_code"] == "INSUFFICIENT_SHARES"

    # Buy exceeding $100,000 cash balance
    too_expensive = await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "AAPL", "transaction_type": "BUY", "quantity": 1000, "price": 500.0},
    )
    assert too_expensive.status_code == 400
    assert too_expensive.json()["error_code"] == "INSUFFICIENT_FUNDS"

    # Unknown ticker
    unknown = await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "NOPE", "transaction_type": "BUY", "quantity": 1},
    )
    assert unknown.status_code == 404


@pytest.mark.asyncio
async def test_sell_entire_position_removes_holding(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Selling 100% of shares removes the holding from the user's portfolio."""
    await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "GOOGL", "transaction_type": "BUY", "quantity": 4, "price": 140.0},
    )
    sell_all = await client.post(
        "/api/v1/transactions",
        headers=auth_headers,
        json={"symbol": "GOOGL", "transaction_type": "SELL", "quantity": 4, "price": 150.0},
    )
    assert sell_all.status_code == 201
    assert sell_all.json()["realized_pnl"] == 40.0

    port_res = await client.get("/api/v1/portfolio", headers=auth_headers)
    assert port_res.status_code == 200
    assert port_res.json()["holdings"] == []
