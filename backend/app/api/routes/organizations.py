from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_tenant, require_org_admin
from app.core.database import get_db
from app.models import AuditLog
from app.schemas import AuditLogOut, OrganizationOut, OrganizationUpdate
from app.services.audit import log_event

router = APIRouter(prefix="/api/organizations", tags=["organizations"])


@router.get("/me", response_model=OrganizationOut)
def get_my_organization(ctx: TenantContext = Depends(get_tenant)):
    return ctx.organization


@router.put("/me", response_model=OrganizationOut)
def update_my_organization(
    body: OrganizationUpdate,
    request: Request,
    ctx: TenantContext = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name", "") is None:
        changes.pop("name")  # name is required; ignore an explicit null
    org = db.merge(ctx.organization)
    for field, value in changes.items():
        setattr(org, field, value)
    log_event(db, "organization.updated", organization_id=org.id, user_id=ctx.user.id,
              target_type="organization", target_id=org.id, details=changes, request=request)
    db.commit()
    db.refresh(org)
    return org


@router.get("/me/audit-logs", response_model=list[AuditLogOut])
def my_audit_logs(ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    # Tenant-scoped: only this organization's events
    stmt = (
        select(AuditLog)
        .where(AuditLog.organization_id == ctx.organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
    )
    return db.scalars(stmt).all()
