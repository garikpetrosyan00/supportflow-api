import pytest
from httpx import AsyncClient

from tests.conftest import register

pytestmark = pytest.mark.anyio


async def test_other_tenant_cannot_discover_or_read_ticket(client: AsyncClient):
    owner_a, org_a = await register(client, email="a@example.com", slug="tenant-a", name="Tenant A")
    owner_b, _ = await register(client, email="b@example.com", slug="tenant-b", name="Tenant B")

    created = await client.post(
        f"/api/v1/organizations/{org_a}/tickets",
        headers=owner_a,
        json={"title": "Private issue", "description": "Tenant A data only", "priority": "high"},
    )
    ticket_id = created.json()["id"]

    list_attempt = await client.get(f"/api/v1/organizations/{org_a}/tickets", headers=owner_b)
    read_attempt = await client.get(
        f"/api/v1/organizations/{org_a}/tickets/{ticket_id}", headers=owner_b
    )
    assert list_attempt.status_code == 404
    assert read_attempt.status_code == 404
    assert list_attempt.json()["detail"] == "Organization not found"
