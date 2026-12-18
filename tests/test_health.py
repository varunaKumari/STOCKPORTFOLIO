import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_healthz_endpoint(client: AsyncClient):
    """Test root /healthz returns StockPortfolio health and DB status."""
    response = await client.get("/healthz")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["service"] == "StockPortfolio"
    assert data["database"] == "connected"
    assert "X-Request-ID" in response.headers


@pytest.mark.asyncio
async def test_v1_health_endpoint_with_request_id(client: AsyncClient):
    """Test /api/v1/health echoes custom X-Request-ID header."""
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "req-test-123"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert response.headers["X-Request-ID"] == "req-test-123"
