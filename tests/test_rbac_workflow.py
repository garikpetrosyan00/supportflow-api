import pytest
from httpx import AsyncClient

from tests.conftest import login, register

pytestmark = pytest.mark.anyio


async def add_member(
    client: AsyncClient,
    owner_headers: dict[str, str],
    organization_id: str,
    *,
    email: str,
    role: str,
) -> dict:
    response = await client.post(
        f"/api/v1/organizations/{organization_id}/members",
        headers=owner_headers,
        json={
            "email": email,
            "password": "MemberPass123!",
            "full_name": role.title() + " User",
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_customer_and_agent_permissions_and_comment_visibility(client: AsyncClient):
    owner_headers, org_id = await register(client)
    customer = await add_member(
        client, owner_headers, org_id, email="customer@example.com", role="customer"
    )
    agent = await add_member(client, owner_headers, org_id, email="agent@example.com", role="agent")
    customer_headers = await login(client, "customer@example.com", "MemberPass123!")
    agent_headers = await login(client, "agent@example.com", "MemberPass123!")

    created = await client.post(
        f"/api/v1/organizations/{org_id}/tickets",
        headers=customer_headers,
        json={
            "title": "Export is broken",
            "description": "Invoice export fails every time.",
            "priority": "high",
        },
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]

    filtered = await client.get(
        f"/api/v1/organizations/{org_id}/tickets?status=open&priority=high&limit=1",
        headers=agent_headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1

    invalid_assignee = await client.patch(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}",
        headers=agent_headers,
        json={"assignee_id": customer["user_id"]},
    )
    assert invalid_assignee.status_code == 422

    forbidden_update = await client.patch(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}",
        headers=customer_headers,
        json={"status": "in_progress"},
    )
    forbidden_internal = await client.post(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}/comments",
        headers=customer_headers,
        json={"body": "Secret note", "is_internal": True},
    )
    assert forbidden_update.status_code == 403
    assert forbidden_internal.status_code == 403

    assigned = await client.patch(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}",
        headers=agent_headers,
        json={"status": "in_progress", "assignee_id": agent["user_id"]},
    )
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "in_progress"

    internal = await client.post(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}/comments",
        headers=agent_headers,
        json={"body": "Investigating stack trace", "is_internal": True},
    )
    public = await client.post(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}/comments",
        headers=agent_headers,
        json={"body": "We are investigating", "is_internal": False},
    )
    assert internal.status_code == public.status_code == 201

    customer_comments = await client.get(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}/comments",
        headers=customer_headers,
    )
    agent_comments = await client.get(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}/comments",
        headers=agent_headers,
    )
    assert len(customer_comments.json()) == 1
    assert len(agent_comments.json()) == 2
    assert customer_comments.json()[0]["body"] == "We are investigating"


async def test_workflow_transition_and_audit_log(client: AsyncClient):
    owner_headers, org_id = await register(client)
    created = await client.post(
        f"/api/v1/organizations/{org_id}/tickets",
        headers=owner_headers,
        json={"title": "Login issue", "description": "Cannot access account"},
    )
    ticket_id = created.json()["id"]

    invalid = await client.patch(
        f"/api/v1/organizations/{org_id}/tickets/{ticket_id}",
        headers=owner_headers,
        json={"status": "resolved"},
    )
    assert invalid.status_code == 409

    for new_status in ("in_progress", "resolved", "closed"):
        response = await client.patch(
            f"/api/v1/organizations/{org_id}/tickets/{ticket_id}",
            headers=owner_headers,
            json={"status": new_status},
        )
        assert response.status_code == 200

    audit = await client.get(f"/api/v1/organizations/{org_id}/audit-logs", headers=owner_headers)
    assert audit.status_code == 200
    actions = [item["action"] for item in audit.json()["items"]]
    assert "organization.created" in actions
    assert "ticket.created" in actions
    assert actions.count("ticket.updated") == 3
