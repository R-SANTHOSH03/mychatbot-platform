from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog


def log_event(
    db: Session,
    action: str,
    *,
    organization_id: str | None = None,
    user_id: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    details: dict | None = None,
    request: Request | None = None,
) -> None:
    """Adds an audit row to the current transaction (caller commits)."""
    db.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            ip_address=request.client.host if request and request.client else None,
        )
    )
