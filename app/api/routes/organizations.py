from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentMembership, CurrentUser, DBSession
from app.core.security import hash_password
from app.models import Membership, Organization, Role, User
from app.schemas.common import Page
from app.schemas.organization import (
    MemberCreate,
    MemberRead,
    MemberRoleUpdate,
    OrganizationCreate,
    OrganizationRead,
)
from app.services.audit import add_audit_log

router = APIRouter(prefix="/organizations", tags=["Organizations & members"])


def require_management(membership: Membership) -> None:
    if membership.role not in {Role.owner, Role.admin}:
        raise HTTPException(status_code=403, detail="Owner or admin role required")


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate, current_user: CurrentUser, db: DBSession
) -> Organization:
    organization = Organization(name=payload.name, slug=payload.slug)
    db.add(organization)
    try:
        await db.flush()
        db.add(
            Membership(organization_id=organization.id, user_id=current_user.id, role=Role.owner)
        )
        add_audit_log(
            db,
            organization_id=organization.id,
            actor_id=current_user.id,
            action="organization.created",
            resource_type="organization",
            resource_id=organization.id,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Organization slug already exists") from None
    await db.refresh(organization)
    return organization


@router.get("", response_model=list[OrganizationRead])
async def list_organizations(current_user: CurrentUser, db: DBSession) -> list[Organization]:
    result = await db.scalars(
        select(Organization)
        .join(Membership)
        .where(Membership.user_id == current_user.id)
        .order_by(Organization.name)
    )
    return list(result)


@router.get("/{organization_id}", response_model=OrganizationRead)
async def get_organization(
    organization_id: UUID, membership: CurrentMembership, db: DBSession
) -> Organization:
    return await db.get(Organization, organization_id)  # type: ignore[return-value]


@router.get("/{organization_id}/members", response_model=Page[MemberRead])
async def list_members(
    organization_id: UUID,
    membership: CurrentMembership,
    db: DBSession,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Page[MemberRead]:
    require_management(membership)
    base = select(Membership, User).join(User).where(Membership.organization_id == organization_id)
    total = await db.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.organization_id == organization_id)
    )
    rows = (await db.execute(base.order_by(User.full_name).limit(limit).offset(offset))).all()
    items = [
        MemberRead(
            id=member.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=member.role,
        )
        for member, user in rows
    ]
    return Page(items=items, total=total or 0, limit=limit, offset=offset)


@router.post(
    "/{organization_id}/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED
)
async def create_member(
    organization_id: UUID,
    payload: MemberCreate,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
) -> MemberRead:
    require_management(membership)
    if payload.role == Role.owner and membership.role != Role.owner:
        raise HTTPException(status_code=403, detail="Only an owner can add another owner")
    if await db.scalar(select(User.id).where(User.email == payload.email.lower())):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()
    new_membership = Membership(organization_id=organization_id, user_id=user.id, role=payload.role)
    db.add(new_membership)
    await db.flush()
    add_audit_log(
        db,
        organization_id=organization_id,
        actor_id=current_user.id,
        action="member.created",
        resource_type="membership",
        resource_id=new_membership.id,
        details={"user_id": str(user.id), "role": payload.role.value},
    )
    await db.commit()
    return MemberRead(
        id=new_membership.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=new_membership.role,
    )


@router.patch("/{organization_id}/members/{member_id}", response_model=MemberRead)
async def update_member_role(
    organization_id: UUID,
    member_id: UUID,
    payload: MemberRoleUpdate,
    membership: CurrentMembership,
    current_user: CurrentUser,
    db: DBSession,
) -> MemberRead:
    require_management(membership)
    target = await db.scalar(
        select(Membership).where(
            Membership.id == member_id, Membership.organization_id == organization_id
        )
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found")
    if target.role == Role.owner or payload.role == Role.owner:
        if membership.role != Role.owner:
            raise HTTPException(status_code=403, detail="Only an owner can change owner roles")
    if target.user_id == current_user.id and target.role == Role.owner:
        raise HTTPException(status_code=409, detail="Owners cannot change their own role")
    old_role = target.role
    target.role = payload.role
    user = await db.get(User, target.user_id)
    add_audit_log(
        db,
        organization_id=organization_id,
        actor_id=current_user.id,
        action="member.role_changed",
        resource_type="membership",
        resource_id=target.id,
        details={"from": old_role.value, "to": payload.role.value},
    )
    await db.commit()
    return MemberRead(
        id=target.id,
        user_id=target.user_id,
        email=user.email,  # type: ignore[union-attr]
        full_name=user.full_name,  # type: ignore[union-attr]
        role=target.role,
    )
