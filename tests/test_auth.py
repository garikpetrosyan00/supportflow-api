import pytest
from httpx import AsyncClient

from tests.conftest import register

pytestmark = pytest.mark.anyio


async def test_register_login_and_current_user(client: AsyncClient):
    headers, _ = await register(client)

    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": "owner@example.com", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"


async def test_duplicate_registration_and_bad_login(client: AsyncClient):
    await register(client)
    duplicate = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner@example.com",
            "password": "StrongPass123!",
            "full_name": "Another Owner",
            "organization_name": "Other",
            "organization_slug": "other",
        },
    )
    assert duplicate.status_code == 409

    bad_login = await client.post(
        "/api/v1/auth/login",
        data={"username": "owner@example.com", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401


async def test_health_and_openapi(client: AsyncClient):
    health = await client.get("/health/live")
    assert health.status_code == 200
    assert health.headers["X-Request-ID"]

    schema = (await client.get("/openapi.json")).json()
    assert schema["info"]["title"] == "SupportFlow API"
    assert "/api/v1/auth/login" in schema["paths"]


async def test_invalid_token_is_rejected(client: AsyncClient):
    response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-valid-token"}
    )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
