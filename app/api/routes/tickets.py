from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.dependencies import CurrentMembership, CurrentUser, DBSession
from app.models import (
    Comment,
    Membership,
    Role,
    Ticket,
    TicketPriority,
    TicketStatus,
)
from app.schemas.common import Page
from app.schemas.ticket import (
    CommentCreate,
    CommentRead,
    TicketCreate,
    TicketRead,
    TicketUpdate,
)
from app.services.audit import add_audit_log

router = APIRouter(prefix="/organizations/{organization_id}/tickets", tags=["Tickets"])
staff_roles = {Role.owner, Role.admin, Role.agent}
allowed_transitions = {
    TicketStatus.open: {TicketStatus.in_progress, TicketStatus.closed},
    TicketStatus.in_progress: {TicketStatus.open, TicketStatus.resolved},
    TicketStatus.resolved: {TicketStatus.in_progress, TicketStatus.closed},
    TicketStatus.closed: {TicketStatus.open},
}


async def visible_ticket(
    db: DBSession,
    organization_id: UUID,
    ticket_id: UUID,
    membership: Membership,
    current_user_id: UUID,
) -> Ticket:
    query = select(Ticket).where(Ticket.id == ticket_id, Ticket.organization_id == organization_id)
    if membership.role == Role.customer:
        query = query.where(Ticket.requester_id == current_user_id)
    ticket = await db.scalar(query)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@router.post("", response_model=TicketRead, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    organization_id: UUID,
    payload: TicketCreate,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
) -> Ticket:
    ticket = Ticket(
        organization_id=organization_id,
        requester_id=current_user.id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
    )
    db.add(ticket)
    await db.flush()
    add_audit_log(
        db,
        organization_id=organization_id,
        actor_id=current_user.id,
        action="ticket.created",
        resource_type="ticket",
        resource_id=ticket.id,
        details={"priority": payload.priority.value},
    )
    await db.commit()
    await db.refresh(ticket)
    return ticket


@router.get("", response_model=Page[TicketRead])
async def list_tickets(
    organization_id: UUID,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
    ticket_status: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: TicketPriority | None = None,
    assignee_id: UUID | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Page[TicketRead]:
    filters = [Ticket.organization_id == organization_id]
    if membership.role == Role.customer:
        filters.append(Ticket.requester_id == current_user.id)
    if ticket_status:
        filters.append(Ticket.status == ticket_status)
    if priority:
        filters.append(Ticket.priority == priority)
    if assignee_id:
        filters.append(Ticket.assignee_id == assignee_id)

    total = await db.scalar(select(func.count()).select_from(Ticket).where(*filters))
    result = await db.scalars(
        select(Ticket)
        .where(*filters)
        .order_by(Ticket.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return Page(items=list(result), total=total or 0, limit=limit, offset=offset)


@router.get("/{ticket_id}", response_model=TicketRead)
async def get_ticket(
    organization_id: UUID,
    ticket_id: UUID,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
) -> Ticket:
    return await visible_ticket(db, organization_id, ticket_id, membership, current_user.id)


@router.patch("/{ticket_id}", response_model=TicketRead)
async def update_ticket(
    organization_id: UUID,
    ticket_id: UUID,
    payload: TicketUpdate,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
) -> Ticket:
    if membership.role not in staff_roles:
        raise HTTPException(status_code=403, detail="Staff role required")
    ticket = await visible_ticket(db, organization_id, ticket_id, membership, current_user.id)
    changes: dict[str, str | None] = {}

    if payload.status is not None and payload.status != ticket.status:
        if payload.status not in allowed_transitions[ticket.status]:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot move ticket from {ticket.status.value} to {payload.status.value}",
            )
        changes["status"] = f"{ticket.status.value} -> {payload.status.value}"
        ticket.status = payload.status
    if payload.priority is not None and payload.priority != ticket.priority:
        changes["priority"] = f"{ticket.priority.value} -> {payload.priority.value}"
        ticket.priority = payload.priority
    if "assignee_id" in payload.model_fields_set:
        if payload.assignee_id is not None:
            assignee = await db.scalar(
                select(Membership).where(
                    Membership.organization_id == organization_id,
                    Membership.user_id == payload.assignee_id,
                    Membership.role.in_(staff_roles),
                )
            )
            if assignee is None:
                raise HTTPException(status_code=422, detail="Assignee must be a staff member")
        changes["assignee_id"] = str(payload.assignee_id) if payload.assignee_id else None
        ticket.assignee_id = payload.assignee_id
    if not changes:
        return ticket

    add_audit_log(
        db,
        organization_id=organization_id,
        actor_id=current_user.id,
        action="ticket.updated",
        resource_type="ticket",
        resource_id=ticket.id,
        details=changes,
    )
    await db.commit()
    await db.refresh(ticket)
    return ticket


@router.get("/{ticket_id}/comments", response_model=list[CommentRead])
async def list_comments(
    organization_id: UUID,
    ticket_id: UUID,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
) -> list[Comment]:
    await visible_ticket(db, organization_id, ticket_id, membership, current_user.id)
    query = select(Comment).where(Comment.ticket_id == ticket_id)
    if membership.role == Role.customer:
        query = query.where(Comment.is_internal.is_(False))
    result = await db.scalars(query.order_by(Comment.created_at))
    return list(result)


@router.post(
    "/{ticket_id}/comments", response_model=CommentRead, status_code=status.HTTP_201_CREATED
)
async def create_comment(
    organization_id: UUID,
    ticket_id: UUID,
    payload: CommentCreate,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
) -> Comment:
    await visible_ticket(db, organization_id, ticket_id, membership, current_user.id)
    if payload.is_internal and membership.role == Role.customer:
        raise HTTPException(status_code=403, detail="Customers cannot create internal comments")
    comment = Comment(
        ticket_id=ticket_id,
        author_id=current_user.id,
        body=payload.body,
        is_internal=payload.is_internal,
    )
    db.add(comment)
    await db.flush()
    add_audit_log(
        db,
        organization_id=organization_id,
        actor_id=current_user.id,
        action="comment.created",
        resource_type="comment",
        resource_id=comment.id,
        details={"ticket_id": str(ticket_id), "internal": payload.is_internal},
    )
    await db.commit()
    await db.refresh(comment)
    return comment
