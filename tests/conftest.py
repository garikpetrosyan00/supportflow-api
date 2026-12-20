import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool, StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app

test_database_url = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite://")
engine_options = (
    {"poolclass": StaticPool}
    if test_database_url.startswith("sqlite")
    else {"poolclass": NullPool}
)
if test_database_url.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
test_engine = create_async_engine(test_database_url, **engine_options)
TestSession = async_sessionmaker(test_engine, expire_on_commit=False, autoflush=False)


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


async def override_get_db() -> AsyncIterator[AsyncSession]:
    async with TestSession() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


@pytest.fixture(autouse=True)
async def reset_database():
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def register(
    client: AsyncClient,
    *,
    email: str = "owner@example.com",
    slug: str = "acme",
    name: str = "Acme",
) -> tuple[dict[str, str], str]:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPass123!",
            "full_name": "Test Owner",
            "organization_name": name,
            "organization_slug": slug,
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    organizations = await client.get("/api/v1/organizations", headers=headers)
    return headers, organizations.json()[0]["id"]


async def login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login", data={"username": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
