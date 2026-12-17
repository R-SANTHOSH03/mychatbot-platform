"""Chatbot management (Phase 2). Every query is scoped to the caller's organization."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.deps import TenantContext, get_tenant, require_org_admin
from app.core.database import get_db
from app.models import Chatbot, ChatbotDomain, KnowledgeDocument
from app.schemas import MessageResponse
from app.schemas.chatbot import (
    NULLABLE_FIELDS,
    ChatbotCreate,
    ChatbotDomainCreate,
    ChatbotDomainOut,
    ChatbotListItem,
    ChatbotOut,
    ChatbotStatusUpdate,
    ChatbotUpdate,
)
from app.services import storage
from app.services.audit import log_event
from app.services.chatbot_ids import generate_public_id
from app.services.vector_store import vector_store

router = APIRouter(prefix="/api/chatbots", tags=["chatbots"])
logger = logging.getLogger("mychatbot.chatbots")

MAX_DOMAINS_PER_CHATBOT = 20


def _get_org_chatbot(db: Session, ctx: TenantContext, chatbot_id: str) -> Chatbot:
    """Load a chatbot ONLY if it belongs to the caller's organization (404 otherwise)."""
    bot = db.scalar(
        select(Chatbot)
        .options(selectinload(Chatbot.domains))
        .where(Chatbot.id == chatbot_id, Chatbot.organization_id == ctx.organization_id)
    )
    if bot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chatbot not found")
    return bot


@router.get("", response_model=list[ChatbotListItem])
def list_chatbots(ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    domain_counts = dict(
        db.execute(
            select(ChatbotDomain.chatbot_id, func.count())
            .where(ChatbotDomain.organization_id == ctx.organization_id)
            .group_by(ChatbotDomain.chatbot_id)
        ).all()
    )
    bots = db.scalars(
        select(Chatbot).where(Chatbot.organization_id == ctx.organization_id).order_by(Chatbot.created_at.desc())
    ).all()
    return [
        ChatbotListItem.model_validate(b).model_copy(update={"domain_count": domain_counts.get(b.id, 0)})
        for b in bots
    ]


@router.post("", response_model=ChatbotOut, status_code=status.HTTP_201_CREATED)
def create_chatbot(body: ChatbotCreate, request: Request,
                   ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    data = body.model_dump()
    data["widget_title"] = data.get("widget_title") or body.name
    bot = Chatbot(
        **data,
        organization_id=ctx.organization_id,  # always from the trusted context
        created_by=ctx.user.id,
        public_id=generate_public_id(db, ctx.organization.slug, body.name),
    )
    db.add(bot)
    db.flush()
    log_event(db, "chatbot.created", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="chatbot", target_id=bot.id, details={"name": bot.name, "public_id": bot.public_id},
              request=request)
    db.commit()
    return _get_org_chatbot(db, ctx, bot.id)


@router.get("/{chatbot_id}", response_model=ChatbotOut)
def get_chatbot(chatbot_id: str, ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    return _get_org_chatbot(db, ctx, chatbot_id)


@router.put("/{chatbot_id}", response_model=ChatbotOut)
def update_chatbot(chatbot_id: str, body: ChatbotUpdate, request: Request,
                   ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    bot = _get_org_chatbot(db, ctx, chatbot_id)
    changes = {
        k: v for k, v in body.model_dump(exclude_unset=True).items()
        if v is not None or k in NULLABLE_FIELDS
    }
    for field, value in changes.items():
        setattr(bot, field, value)
    log_event(db, "chatbot.updated", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="chatbot", target_id=bot.id, details={"fields": sorted(changes)}, request=request)
    db.commit()
    return _get_org_chatbot(db, ctx, bot.id)


@router.patch("/{chatbot_id}/status", response_model=ChatbotOut)
def set_chatbot_status(chatbot_id: str, body: ChatbotStatusUpdate, request: Request,
                       ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    bot = _get_org_chatbot(db, ctx, chatbot_id)
    bot.is_active = body.is_active
    log_event(db, "chatbot.activated" if body.is_active else "chatbot.deactivated",
              organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="chatbot", target_id=bot.id, request=request)
    db.commit()
    return _get_org_chatbot(db, ctx, bot.id)


@router.delete("/{chatbot_id}", response_model=MessageResponse)
def delete_chatbot(chatbot_id: str, request: Request,
                   ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    bot = _get_org_chatbot(db, ctx, chatbot_id)
    log_event(db, "chatbot.deleted", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="chatbot", target_id=bot.id, details={"name": bot.name, "public_id": bot.public_id},
              request=request)
    # Remove this chatbot's vectors and files first; PostgreSQL rows cascade on delete.
    has_documents = db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.chatbot_id == bot.id).limit(1))
    if has_documents:
        try:
            vector_store.delete(ctx.organization_id, chatbot_id=bot.id)
        except Exception:
            logger.exception("Could not delete vectors for chatbot %s", bot.id)
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Vector database unavailable. Please try again.")
    storage.delete_chatbot_files(ctx.organization_id, bot.id)
    db.delete(bot)  # domains, documents and chunks cascade
    db.commit()
    return MessageResponse(message="Chatbot deleted")


# ---------- Allowed website domains ----------

@router.get("/{chatbot_id}/domains", response_model=list[ChatbotDomainOut])
def list_domains(chatbot_id: str, ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    return _get_org_chatbot(db, ctx, chatbot_id).domains


@router.post("/{chatbot_id}/domains", response_model=ChatbotDomainOut, status_code=status.HTTP_201_CREATED)
def add_domain(chatbot_id: str, body: ChatbotDomainCreate, request: Request,
               ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    bot = _get_org_chatbot(db, ctx, chatbot_id)
    if len(bot.domains) >= MAX_DOMAINS_PER_CHATBOT:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"A chatbot can have at most {MAX_DOMAINS_PER_CHATBOT} domains")
    if any(d.domain == body.domain for d in bot.domains):
        raise HTTPException(status.HTTP_409_CONFLICT, "This domain is already added")

    domain = ChatbotDomain(organization_id=ctx.organization_id, chatbot_id=bot.id, domain=body.domain)
    db.add(domain)
    log_event(db, "chatbot.domain_added", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="chatbot", target_id=bot.id, details={"domain": body.domain}, request=request)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This domain is already added")
    db.refresh(domain)
    return domain


@router.delete("/{chatbot_id}/domains/{domain_id}", response_model=MessageResponse)
def remove_domain(chatbot_id: str, domain_id: str, request: Request,
                  ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    bot = _get_org_chatbot(db, ctx, chatbot_id)
    domain = db.scalar(
        select(ChatbotDomain).where(
            ChatbotDomain.id == domain_id,
            ChatbotDomain.chatbot_id == bot.id,
            ChatbotDomain.organization_id == ctx.organization_id,
        )
    )
    if domain is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Domain not found")
    log_event(db, "chatbot.domain_removed", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="chatbot", target_id=bot.id, details={"domain": domain.domain}, request=request)
    db.delete(domain)
    db.commit()
    return MessageResponse(message="Domain removed")
