"""Authentication + tenant isolation dependencies.

Rule from the project plan: never trust an organization_id supplied by the client.
The tenant is always resolved from the authenticated user's DB record.
"""

from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Organization, User, UserRole

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    try:
        payload = decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise unauthorized

    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise unauthorized

    # Block users of deactivated companies
    if user.organization_id:
        org = db.get(Organization, user.organization_id)
        if org is None or not org.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Organization is deactivated")
    return user


@dataclass
class TenantContext:
    """The resolved tenant for a company user. Use ctx.organization_id in EVERY query."""

    user: User
    organization: Organization

    @property
    def organization_id(self) -> str:
        return self.organization.id


def get_tenant(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> TenantContext:
    if user.organization_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This action requires a company account")
    org = db.get(Organization, user.organization_id)
    return TenantContext(user=user, organization=org)


def require_org_admin(ctx: TenantContext = Depends(get_tenant)) -> TenantContext:
    if ctx.user.role != UserRole.ORG_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Company admin permission required")
    return ctx


def require_super_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Super admin permission required")
    return user
