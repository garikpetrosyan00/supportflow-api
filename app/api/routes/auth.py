from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, DBSession
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Membership, Organization, Role, User
from app.schemas.auth import RegisterRequest, Token, UserRead
from app.services.audit import add_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: DBSession) -> Token:
    conflict = await db.scalar(
        select(User.id)
        .where(User.email == payload.email.lower())
        .union_all(select(Organization.id).where(Organization.slug == payload.organization_slug))
    )
    if conflict:
        raise HTTPException(status_code=409, detail="Email or organization slug already exists")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    organization = Organization(name=payload.organization_name, slug=payload.organization_slug)
    db.add_all([user, organization])
    await db.flush()
    db.add(Membership(organization_id=organization.id, user_id=user.id, role=Role.owner))
    add_audit_log(
        db,
        organization_id=organization.id,
        actor_id=user.id,
        action="organization.created",
        resource_type="organization",
        resource_id=organization.id,
        details={"slug": organization.slug},
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="Email or organization slug already exists"
        ) from None
    return Token(access_token=create_access_token(user.id))


@router.post("/login", response_model=Token)
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DBSession) -> Token:
    user = await db.scalar(select(User).where(User.email == form.username.lower()))
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="User account is disabled")
    return Token(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserRead)
async def me(current_user: CurrentUser) -> User:
    return current_user
