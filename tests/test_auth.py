import pytest
from httpx import AsyncClient

from app.services.auth import AuthService


@pytest.mark.asyncio
async def test_register_and_login_success(client: AsyncClient):
    """Test registering a new user and logging in with JWT."""
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "newuser@stockportfolio.com",
            "password": "StrongPassword123!",
            "full_name": "New Investor",
        },
    )
    assert reg_res.status_code == 201
    user_data = reg_res.json()
    assert user_data["email"] == "newuser@stockportfolio.com"
    assert user_data["cash_balance"] == 100000.0

    # Duplicate email fails with 409 Conflict
    dup_res = await client.post(
        "/api/v1/auth/register",
        json={"email": "newuser@stockportfolio.com", "password": "StrongPassword123!"},
    )
    assert dup_res.status_code == 409

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "newuser@stockportfolio.com", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    token_data = login_res.json()
    assert "access_token" in token_data
    assert token_data["token_type"] == "bearer"
    assert token_data["expires_in"] > 0


@pytest.mark.asyncio
async def test_login_invalid_credentials(client: AsyncClient, test_user):
    """Test login fails for wrong password or unknown email."""
    wrong_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": test_user.email, "password": "WrongPassword!"},
    )
    assert wrong_pw.status_code == 401
    assert "Incorrect email or password" in wrong_pw.json()["detail"]

    missing_user = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@stockportfolio.com", "password": "SomePassword!"},
    )
    assert missing_user.status_code == 401


@pytest.mark.asyncio
async def test_social_auth_providers(client: AsyncClient):
    """Test mock social auth with JSON body for google/facebook and invalid provider."""
    g_res = await client.post(
        "/api/v1/auth/social?provider=google",
        json={"token": "mock-google-token"},
    )
    assert g_res.status_code == 200
    assert g_res.json()["provider"] == "google"
    assert "access_token" in g_res.json()

    fb_res = await client.post(
        "/api/v1/auth/social?provider=facebook",
        json={"token": "mock-facebook-token"},
    )
    assert fb_res.status_code == 200
    assert fb_res.json()["provider"] == "facebook"

    bad_res = await client.post(
        "/api/v1/auth/social?provider=twitter",
        json={"token": "mock-token"},
    )
    assert bad_res.status_code == 400
    assert "Invalid provider" in bad_res.json()["detail"]


@pytest.mark.asyncio
async def test_profile_me_and_update(client: AsyncClient, auth_headers: dict):
    """Test GET /api/v1/auth/me and PATCH /api/v1/auth/me."""
    me_res = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "investor@stockportfolio.com"

    patch_res = await client.patch(
        "/api/v1/auth/me",
        headers=auth_headers,
        json={"full_name": "Updated Investor"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["full_name"] == "Updated Investor"


@pytest.mark.asyncio
async def test_protected_endpoint_auth_checks(client: AsyncClient, db_session):
    """Test missing and invalid JWT tokens are rejected."""
    no_auth = await client.get("/api/v1/portfolio")
    assert no_auth.status_code == 403

    bad_auth = await client.get(
        "/api/v1/portfolio",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert bad_auth.status_code == 401

    # Token with missing/non-int sub must safely return None in AuthService
    auth_service = AuthService(db_session)
    assert await auth_service.verify_token("invalid.jwt.token") is None


@pytest.mark.asyncio
async def test_legacy_unversioned_auth_compatibility(client: AsyncClient, test_user):
    """Ensure legacy /auth/login route remains compatible."""
    res = await client.post(
        "/auth/login",
        json={"email": test_user.email, "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    assert "access_token" in res.json()
