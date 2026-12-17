"""Conversation history API (tenant-scoped): list with filters + search, and read a conversation."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_tenant
from app.core.database import get_db
from app.models import Conversation, Message
from app.schemas.chat import ConversationOut, ConversationPage, MessageOut

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _get_org_conversation(db: Session, ctx: TenantContext, conversation_id: str) -> Conversation:
    conv = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id, Conversation.organization_id == ctx.organization_id
    ))
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return conv


@router.get("", response_model=ConversationPage)
def list_conversations(
    chatbot_id: str | None = None,
    channel: str | None = Query(default=None, pattern="^(widget|playground)$"),
    unanswered_only: bool = False,
    q: str | None = Query(default=None, max_length=100, description="Search the words of the conversation"),
    days: int | None = Query(default=None, ge=1, le=365, description="Only conversations active in the last N days"),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: TenantContext = Depends(get_tenant),
    db: Session = Depends(get_db),
):
    org = ctx.organization_id
    conditions = [Conversation.organization_id == org]
    if chatbot_id:
        conditions.append(Conversation.chatbot_id == chatbot_id)
    if channel:
        conditions.append(Conversation.channel == channel)
    if unanswered_only:
        conditions.append(Conversation.unanswered_count > 0)
    if days:
        conditions.append(Conversation.last_message_at >= datetime.now(timezone.utc) - timedelta(days=days))
    if q and q.strip():
        # autoescape: the visitor-typed % and _ are matched literally, never as wildcards
        conditions.append(select(Message.id).where(
            Message.conversation_id == Conversation.id,
            Message.organization_id == org,
            Message.content.icontains(q.strip(), autoescape=True),
        ).exists())

    total = db.scalar(select(func.count(Conversation.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(Conversation).where(*conditions)
        .order_by(Conversation.last_message_at.desc().nulls_last(), Conversation.created_at.desc())
        .offset(offset).limit(limit)
    ).all()
    return ConversationPage(items=[ConversationOut.model_validate(c) for c in rows], total=total)


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: str, ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    return _get_org_conversation(db, ctx, conversation_id)


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
def get_messages(conversation_id: str, ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    conv = _get_org_conversation(db, ctx, conversation_id)
    return db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id, Message.organization_id == ctx.organization_id)
        .order_by(Message.created_at)
    ).all()
