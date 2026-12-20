import pytest
from httpx import AsyncClient

from tests.conftest import login, register
from tests.test_rbac_workflow import add_member

pytestmark = pytest.mark.anyio


async def test_organization_and_member_management(client: AsyncClient):
    owner_headers, org_id = await register(client)

    organization = await client.get(f"/api/v1/organizations/{org_id}", headers=owner_headers)
    assert organization.status_code == 200
    assert organization.json()["slug"] == "acme"

    created_org = await client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Second Workspace", "slug": "second-workspace"},
    )
    assert created_org.status_code == 201
    duplicate = await client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Duplicate", "slug": "second-workspace"},
    )
    assert duplicate.status_code == 409

    agent = await add_member(
        client, owner_headers, org_id, email="promote@example.com", role="agent"
    )
    page = await client.get(
        f"/api/v1/organizations/{org_id}/members?limit=1", headers=owner_headers
    )
    assert page.status_code == 200
    assert page.json()["total"] == 2
    assert len(page.json()["items"]) == 1

    promoted = await client.patch(
        f"/api/v1/organizations/{org_id}/members/{agent['id']}",
        headers=owner_headers,
        json={"role": "admin"},
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"

    owner_membership = next(
        item
        for item in (
            await client.get(f"/api/v1/organizations/{org_id}/members", headers=owner_headers)
        ).json()["items"]
        if item["role"] == "owner"
    )
    self_demotion = await client.patch(
        f"/api/v1/organizations/{org_id}/members/{owner_membership['id']}",
        headers=owner_headers,
        json={"role": "admin"},
    )
    assert self_demotion.status_code == 409


async def test_customer_cannot_manage_members_or_read_audit(client: AsyncClient):
    owner_headers, org_id = await register(client)
    await add_member(client, owner_headers, org_id, email="limited@example.com", role="customer")
    customer_headers = await login(client, "limited@example.com", "MemberPass123!")

    members = await client.get(f"/api/v1/organizations/{org_id}/members", headers=customer_headers)
    audit = await client.get(f"/api/v1/organizations/{org_id}/audit-logs", headers=customer_headers)
    assert members.status_code == 403
    assert audit.status_code == 403
