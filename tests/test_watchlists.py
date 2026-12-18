import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_watchlist_crud_lifecycle(
    client: AsyncClient, auth_headers: dict, sample_tickers
):
    """Test adding, listing, updating, duplicate-checking, and deleting watchlist items."""
    add_res = await client.post(
        "/api/v1/watchlists",
        headers=auth_headers,
        json={"symbol": "AAPL", "target_price": 220.0, "notes": "Wait for dip"},
    )
    assert add_res.status_code == 201
    item = add_res.json()
    assert item["symbol"] == "AAPL"
    assert item["target_price"] == 220.0
    assert item["current_price"] is not None
    assert item["distance_to_target_pct"] is not None

    # Duplicate fails with 409
    dup_res = await client.post(
        "/api/v1/watchlists",
        headers=auth_headers,
        json={"symbol": "AAPL"},
    )
    assert dup_res.status_code == 409

    list_res = await client.get("/api/v1/watchlists", headers=auth_headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    patch_res = await client.patch(
        "/api/v1/watchlists/AAPL",
        headers=auth_headers,
        json={"target_price": 250.0, "notes": "Updated target"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["target_price"] == 250.0
    assert patch_res.json()["notes"] == "Updated target"

    del_res = await client.delete("/api/v1/watchlists/AAPL", headers=auth_headers)
    assert del_res.status_code == 204

    after_del = await client.get("/api/v1/watchlists", headers=auth_headers)
    assert after_del.json()["total"] == 0
