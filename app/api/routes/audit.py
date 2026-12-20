from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.api.dependencies import CurrentMembership, DBSession
from app.models import AuditLog, Role
from app.schemas.audit import AuditLogRead
from app.schemas.common import Page

router = APIRouter(prefix="/organizations/{organization_id}/audit-logs", tags=["Audit logs"])


@router.get("", response_model=Page[AuditLogRead])
async def list_audit_logs(
    organization_id: UUID,
    membership: CurrentMembership,
    db: DBSession,
    action: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Page[AuditLogRead]:
    if membership.role not in {Role.owner, Role.admin}:
        raise HTTPException(status_code=403, detail="Owner or admin role required")
    filters = [AuditLog.organization_id == organization_id]
    if action:
        filters.append(AuditLog.action == action)
    total = await db.scalar(select(func.count()).select_from(AuditLog).where(*filters))
    result = await db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return Page(items=list(result), total=total or 0, limit=limit, offset=offset)
