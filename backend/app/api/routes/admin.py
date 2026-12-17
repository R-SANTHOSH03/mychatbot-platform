"""Platform Super Admin: view and manage all registered companies."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_super_admin
from app.core.database import get_db
from app.models import (
    AuditLog,
    Chatbot,
    Conversation,
    DocumentChunk,
    DocumentStatus,
    KnowledgeDocument,
    Message,
    MessageRole,
    MessageStatus,
    Organization,
    UsageRecord,
    UsageType,
    User,
)
from app.schemas import AuditLogOut, OrganizationAdminOut, OrganizationStatusUpdate
from app.services.audit import log_event

router = APIRouter(prefix="/api/admin", tags=["super-admin"])


@router.get("/stats")
def platform_stats(_: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    total_orgs = db.scalar(select(func.count()).select_from(Organization))
    active_orgs = db.scalar(select(func.count()).select_from(Organization).where(Organization.is_active.is_(True)))
    total_users = db.scalar(select(func.count()).select_from(User).where(User.organization_id.is_not(None)))
    total_bots = db.scalar(select(func.count()).select_from(Chatbot))
    active_bots = db.scalar(select(func.count()).select_from(Chatbot).where(Chatbot.is_active.is_(True)))
    total_docs = db.scalar(select(func.count()).select_from(KnowledgeDocument))
    failed_docs = db.scalar(
        select(func.count()).select_from(KnowledgeDocument).where(KnowledgeDocument.status == DocumentStatus.FAILED)
    )
    total_chunks = db.scalar(select(func.count()).select_from(DocumentChunk))
    total_conversations = db.scalar(select(func.count()).select_from(Conversation))
    total_replies = db.scalar(select(func.count()).select_from(Message).where(Message.status.is_not(None)))
    unanswered = db.scalar(
        select(func.count()).select_from(Message).where(Message.status == MessageStatus.UNANSWERED)
    )
    failed_replies = db.scalar(select(func.count()).select_from(Message).where(Message.status == MessageStatus.ERROR))
    total_tokens = db.scalar(select(func.coalesce(func.sum(UsageRecord.total_tokens), 0)))  # usage ledger
    return {
        "total_conversations": total_conversations,
        "total_replies": total_replies,
        "unanswered_replies": unanswered,
        "failed_replies": failed_replies,
        "total_tokens": int(total_tokens or 0),
        "total_documents": total_docs,
        "failed_documents": failed_docs,
        "total_chunks": total_chunks,
        "total_organizations": total_orgs,
        "active_organizations": active_orgs,
        "total_users": total_users,
        "total_chatbots": total_bots,
        "active_chatbots": active_bots,
    }


@router.get("/usage")
def platform_usage(days: int = Query(default=30, ge=1, le=365), _: User = Depends(require_super_admin),
                   db: Session = Depends(get_db)):
    """Per-company activity and AI token usage for the last N days. Counts only - never conversation content."""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    def per_org(stmt):
        return dict(db.execute(stmt).all())

    conversations = per_org(select(Conversation.organization_id, func.count())
                            .where(Conversation.created_at >= since).group_by(Conversation.organization_id))
    questions = per_org(select(Message.organization_id, func.count())
                        .where(Message.created_at >= since, Message.role == MessageRole.USER)
                        .group_by(Message.organization_id))
    unanswered = per_org(select(Message.organization_id, func.count())
                         .where(Message.created_at >= since, Message.status == MessageStatus.UNANSWERED)
                         .group_by(Message.organization_id))
    tokens: dict[str, dict[str, int]] = {}
    for org_id, usage_type, total in db.execute(
        select(UsageRecord.organization_id, UsageRecord.usage_type, func.coalesce(func.sum(UsageRecord.total_tokens), 0))
        .where(UsageRecord.created_at >= since).group_by(UsageRecord.organization_id, UsageRecord.usage_type)
    ).all():
        tokens.setdefault(org_id, {})[usage_type] = int(total)

    rows = []
    for org in db.scalars(select(Organization).order_by(Organization.name)).all():
        t = tokens.get(org.id, {})
        chat = t.get(UsageType.CHAT, 0)
        rows.append({
            "organization_id": org.id, "name": org.name, "is_active": org.is_active,
            "conversations": conversations.get(org.id, 0), "questions": questions.get(org.id, 0),
            "unanswered": unanswered.get(org.id, 0),
            "tokens_chat": chat, "tokens_embedding": sum(t.values()) - chat, "tokens_total": sum(t.values()),
        })
    rows.sort(key=lambda r: (-r["tokens_total"], r["name"].lower()))
    return {"period_days": days, "organizations": rows}


@router.get("/organizations", response_model=list[OrganizationAdminOut])
def list_organizations(_: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    counts = dict(
        db.execute(
            select(User.organization_id, func.count()).where(User.organization_id.is_not(None))
            .group_by(User.organization_id)
        ).all()
    )
    bot_counts = dict(
        db.execute(select(Chatbot.organization_id, func.count()).group_by(Chatbot.organization_id)).all()
    )
    orgs = db.scalars(select(Organization).order_by(Organization.created_at.desc())).all()
    return [
        OrganizationAdminOut.model_validate(o).model_copy(
            update={"user_count": counts.get(o.id, 0), "chatbot_count": bot_counts.get(o.id, 0)}
        )
        for o in orgs
    ]


@router.patch("/organizations/{org_id}/status", response_model=OrganizationAdminOut)
def set_organization_status(org_id: str, body: OrganizationStatusUpdate, request: Request,
                            admin: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    org.is_active = body.is_active
    log_event(db, "organization.activated" if body.is_active else "organization.deactivated",
              organization_id=org.id, user_id=admin.id, target_type="organization", target_id=org.id,
              request=request)
    db.commit()
    db.refresh(org)
    count = db.scalar(select(func.count()).select_from(User).where(User.organization_id == org.id))
    bots = db.scalar(select(func.count()).select_from(Chatbot).where(Chatbot.organization_id == org.id))
    return OrganizationAdminOut.model_validate(org).model_copy(update={"user_count": count, "chatbot_count": bots})


@router.get("/audit-logs", response_model=list[AuditLogOut])
def platform_audit_logs(_: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    return db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200)).all()
