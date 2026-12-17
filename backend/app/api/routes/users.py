"""Company team management. Every query is scoped to the caller's organization."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_tenant, require_org_admin
from app.core.database import get_db
from app.core.security import hash_password
from app.models import User, UserRole
from app.schemas import MessageResponse, UserCreate, UserOut, UserUpdate
from app.services.audit import log_event

router = APIRouter(prefix="/api/users", tags=["users"])

COMPANY_ROLES = {UserRole.ORG_ADMIN, UserRole.ORG_MEMBER}


def _get_org_user(db: Session, ctx: TenantContext, user_id: str) -> User:
    """Fetch a user ONLY if it belongs to the caller's organization (404 otherwise)."""
    user = db.scalar(select(User).where(User.id == user_id, User.organization_id == ctx.organization_id))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


def _admin_count(db: Session, org_id: str) -> int:
    return db.scalar(
        select(func.count()).select_from(User).where(
            User.organization_id == org_id, User.role == UserRole.ORG_ADMIN, User.is_active.is_(True)
        )
    )


@router.get("", response_model=list[UserOut])
def list_users(ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    stmt = select(User).where(User.organization_id == ctx.organization_id).order_by(User.created_at)
    return db.scalars(stmt).all()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, request: Request,
                ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    if body.role not in COMPANY_ROLES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid role")
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    user = User(
        organization_id=ctx.organization_id,  # always from the trusted context
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(user)
    db.flush()
    log_event(db, "user.created", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="user", target_id=user.id, details={"email": email, "role": body.role.value},
              request=request)
    db.commit()
    return user


@router.put("/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, request: Request,
                ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    user = _get_org_user(db, ctx, user_id)
    changes = body.model_dump(exclude_unset=True)

    if "role" in changes and changes["role"] not in COMPANY_ROLES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid role")

    demoting = changes.get("role") == UserRole.ORG_MEMBER or changes.get("is_active") is False
    if demoting and user.role == UserRole.ORG_ADMIN and _admin_count(db, ctx.organization_id) <= 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The organization must keep at least one active admin")

    for field, value in changes.items():
        setattr(user, field, value)
    log_event(db, "user.updated", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="user", target_id=user.id,
              details={k: (v.value if hasattr(v, "value") else v) for k, v in changes.items()}, request=request)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", response_model=MessageResponse)
def delete_user(user_id: str, request: Request,
                ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    user = _get_org_user(db, ctx, user_id)
    if user.id == ctx.user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account")
    if user.role == UserRole.ORG_ADMIN and _admin_count(db, ctx.organization_id) <= 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The organization must keep at least one active admin")
    log_event(db, "user.deleted", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="user", target_id=user.id, details={"email": user.email}, request=request)
    db.delete(user)
    db.commit()
    return MessageResponse(message="User deleted")
