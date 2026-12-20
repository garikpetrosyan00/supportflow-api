import asyncio

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import AsyncSessionFactory
from app.models import (
    Comment,
    Membership,
    Organization,
    Role,
    Ticket,
    TicketPriority,
    TicketStatus,
    User,
)
from app.services.audit import add_audit_log

DEMO_PASSWORD = "DemoPass123!"


async def seed() -> None:
    async with AsyncSessionFactory() as db:
        if await db.scalar(select(Organization.id).where(Organization.slug == "acme-demo")):
            print("Demo data already exists; nothing changed.")
            return

        owner = User(
            email="owner@demo.test",
            full_name="Olivia Owner",
            password_hash=hash_password(DEMO_PASSWORD),
        )
        agent = User(
            email="agent@demo.test",
            full_name="Alex Agent",
            password_hash=hash_password(DEMO_PASSWORD),
        )
        customer = User(
            email="customer@demo.test",
            full_name="Casey Customer",
            password_hash=hash_password(DEMO_PASSWORD),
        )
        organization = Organization(name="Acme Demo", slug="acme-demo")
        db.add_all([owner, agent, customer, organization])
        await db.flush()
        db.add_all(
            [
                Membership(organization_id=organization.id, user_id=owner.id, role=Role.owner),
                Membership(organization_id=organization.id, user_id=agent.id, role=Role.agent),
                Membership(
                    organization_id=organization.id,
                    user_id=customer.id,
                    role=Role.customer,
                ),
            ]
        )
        ticket = Ticket(
            organization_id=organization.id,
            requester_id=customer.id,
            assignee_id=agent.id,
            title="Invoice PDF export fails",
            description="The November invoice export returns an error after a few seconds.",
            priority=TicketPriority.high,
            status=TicketStatus.in_progress,
        )
        db.add(ticket)
        await db.flush()
        db.add_all(
            [
                Comment(
                    ticket_id=ticket.id,
                    author_id=agent.id,
                    body="The export worker timed out; checking the queue.",
                    is_internal=True,
                ),
                Comment(
                    ticket_id=ticket.id,
                    author_id=agent.id,
                    body="We found the issue and are preparing a fix.",
                    is_internal=False,
                ),
            ]
        )
        add_audit_log(
            db,
            organization_id=organization.id,
            actor_id=owner.id,
            action="demo.seeded",
            resource_type="organization",
            resource_id=organization.id,
        )
        await db.commit()
        print("Demo data created.")
        print(f"Organization ID: {organization.id}")
        print("Users: owner@demo.test, agent@demo.test, customer@demo.test")
        print(f"Password: {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(seed())
