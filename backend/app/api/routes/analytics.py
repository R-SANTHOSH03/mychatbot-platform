"""Company analytics (Phase 6). Every query is filtered by the caller's organization.

Days are calendar days in UTC. Token totals come from the usage ledger (usage_records).
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Date, cast, func, literal_column, select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_tenant
from app.core.database import get_db
from app.models import (
    Chatbot,
    Conversation,
    DocumentChunk,
    DocumentStatus,
    KnowledgeDocument,
    Message,
    MessageRole,
    MessageStatus,
    UsageRecord,
    UsageType,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _since(days: int) -> datetime:
    start = datetime.now(timezone.utc).date() - timedelta(days=days - 1)
    return datetime(start.year, start.month, start.day, tzinfo=timezone.utc)


def _scope(stmt, model, org_id: str, chatbot_id: str | None):
    stmt = stmt.where(model.organization_id == org_id)
    if chatbot_id:
        stmt = stmt.where(model.chatbot_id == chatbot_id)
    return stmt


def _check_chatbot(db: Session, org_id: str, chatbot_id: str | None) -> None:
    """A chatbot filter must name one of THIS company's chatbots (other companies' ids look like 404)."""
    if chatbot_id and db.scalar(
        select(Chatbot.id).where(Chatbot.id == chatbot_id, Chatbot.organization_id == org_id)
    ) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chatbot not found")


def _day(column):
    return cast(func.timezone(literal_column("'UTC'"), column), Date)


def _normalized(column):
    """'How can I apply?' and 'how can i  apply' count as the same question."""
    collapsed = func.regexp_replace(func.lower(func.trim(column)), r"\s+", " ", "g")
    return func.regexp_replace(collapsed, r"[\s?.!]+$", "")


@router.get("/overview")
def overview(days: int = Query(default=30, ge=1, le=365), chatbot_id: str | None = None,
             ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    org, since = ctx.organization_id, _since(days)
    _check_chatbot(db, org, chatbot_id)

    conv = db.execute(_scope(select(
        func.count(Conversation.id),
        func.count(Conversation.id).filter(Conversation.channel == "widget"),
        func.count(Conversation.id).filter(Conversation.channel == "playground"),
    ).where(Conversation.created_at >= since), Conversation, org, chatbot_id)).one()

    msg = db.execute(_scope(select(
        func.count(Message.id).filter(Message.role == MessageRole.USER),
        func.count(Message.id).filter(Message.role == MessageRole.ASSISTANT),
        func.count(Message.id).filter(Message.status == MessageStatus.ANSWERED),
        func.count(Message.id).filter(Message.status == MessageStatus.UNANSWERED),
        func.count(Message.id).filter(Message.status == MessageStatus.BLOCKED),
        func.count(Message.id).filter(Message.status == MessageStatus.ERROR),
        func.avg(Message.latency_ms).filter(Message.role == MessageRole.ASSISTANT),
    ).where(Message.created_at >= since), Message, org, chatbot_id)).one()
    questions, replies, answered, unanswered, blocked, errors, avg_latency = msg

    tokens = {UsageType.CHAT: 0, UsageType.QUERY_EMBEDDING: 0, UsageType.DOCUMENT_EMBEDDING: 0}
    for usage_type, total in db.execute(_scope(
        select(UsageRecord.usage_type, func.coalesce(func.sum(UsageRecord.total_tokens), 0))
        .where(UsageRecord.created_at >= since), UsageRecord, org, chatbot_id
    ).group_by(UsageRecord.usage_type)).all():
        tokens[usage_type] = int(total)

    bots = db.execute(select(Chatbot.id, Chatbot.name, Chatbot.is_active)
                      .where(Chatbot.organization_id == org).order_by(Chatbot.created_at)).all()

    doc_counts = dict(db.execute(_scope(
        select(KnowledgeDocument.status, func.count()), KnowledgeDocument, org, chatbot_id
    ).group_by(KnowledgeDocument.status)).all())
    chunks = db.scalar(_scope(select(func.count(DocumentChunk.id)), DocumentChunk, org, chatbot_id))

    # Per-chatbot usage table (one grouped query per measure; every one filtered by organization)
    def per_bot(stmt):
        return dict(db.execute(stmt).all())

    conv_by_bot = per_bot(select(Conversation.chatbot_id, func.count()).where(
        Conversation.organization_id == org, Conversation.created_at >= since).group_by(Conversation.chatbot_id))
    q_by_bot = per_bot(select(Message.chatbot_id, func.count()).where(
        Message.organization_id == org, Message.created_at >= since, Message.role == MessageRole.USER
    ).group_by(Message.chatbot_id))
    un_by_bot = per_bot(select(Message.chatbot_id, func.count()).where(
        Message.organization_id == org, Message.created_at >= since, Message.status == MessageStatus.UNANSWERED
    ).group_by(Message.chatbot_id))
    tok_by_bot = per_bot(select(UsageRecord.chatbot_id, func.coalesce(func.sum(UsageRecord.total_tokens), 0)).where(
        UsageRecord.organization_id == org, UsageRecord.created_at >= since).group_by(UsageRecord.chatbot_id))
    docs_by_bot = per_bot(select(KnowledgeDocument.chatbot_id, func.count()).where(
        KnowledgeDocument.organization_id == org, KnowledgeDocument.status == DocumentStatus.READY
    ).group_by(KnowledgeDocument.chatbot_id))

    return {
        "period_days": days,
        "conversations": conv[0],
        "conversations_by_channel": {"widget": conv[1], "playground": conv[2]},
        "questions": questions,
        "replies": replies,
        "answered": answered,
        "unanswered": unanswered,
        "blocked": blocked,
        "errors": errors,
        "answer_rate": round(answered / replies, 4) if replies else None,
        "avg_latency_ms": int(avg_latency) if avg_latency is not None else None,
        "tokens": {**tokens, "total": sum(tokens.values())},
        "chatbots": {"total": len(bots), "active": sum(1 for b in bots if b.is_active)},
        "documents": {
            "total": sum(doc_counts.values()),
            "ready": doc_counts.get(DocumentStatus.READY, 0),
            "processing": doc_counts.get(DocumentStatus.PENDING, 0) + doc_counts.get(DocumentStatus.PROCESSING, 0),
            "failed": doc_counts.get(DocumentStatus.FAILED, 0),
            "chunks": chunks or 0,
        },
        "per_chatbot": [
            {
                "chatbot_id": b.id, "name": b.name, "is_active": b.is_active,
                "conversations": conv_by_bot.get(b.id, 0), "questions": q_by_bot.get(b.id, 0),
                "unanswered": un_by_bot.get(b.id, 0), "tokens": int(tok_by_bot.get(b.id, 0)),
                "ready_documents": docs_by_bot.get(b.id, 0),
            }
            for b in bots if not chatbot_id or b.id == chatbot_id
        ],
    }


@router.get("/conversations")
def daily_trend(days: int = Query(default=30, ge=1, le=365), chatbot_id: str | None = None,
                ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    """Daily series with every day present (zeros included), oldest first."""
    org, since = ctx.organization_id, _since(days)
    _check_chatbot(db, org, chatbot_id)

    def series(stmt) -> dict:
        return {d: int(n) for d, n in db.execute(stmt).all()}

    c_day, m_day, u_day = (_day(m.created_at).label("d") for m in (Conversation, Message, UsageRecord))
    conversations = series(_scope(select(c_day, func.count()).where(Conversation.created_at >= since),
                                  Conversation, org, chatbot_id).group_by(c_day))
    questions = series(_scope(select(m_day, func.count()).where(
        Message.created_at >= since, Message.role == MessageRole.USER), Message, org, chatbot_id).group_by(m_day))
    unanswered = series(_scope(select(m_day, func.count()).where(
        Message.created_at >= since, Message.status == MessageStatus.UNANSWERED), Message, org, chatbot_id).group_by(m_day))
    tokens = series(_scope(select(u_day, func.coalesce(func.sum(UsageRecord.total_tokens), 0)).where(
        UsageRecord.created_at >= since), UsageRecord, org, chatbot_id).group_by(u_day))

    start = since.date()
    points = []
    for i in range(days):
        d = start + timedelta(days=i)
        points.append({"date": d.isoformat(), "conversations": conversations.get(d, 0), "questions": questions.get(d, 0),
                       "unanswered": unanswered.get(d, 0), "tokens": tokens.get(d, 0)})
    return points


@router.get("/popular-questions")
def popular_questions(days: int = Query(default=30, ge=1, le=365), chatbot_id: str | None = None,
                      channel: str | None = Query(default=None, pattern="^(widget|playground)$"),
                      unanswered_only: bool = False, limit: int = Query(default=10, ge=1, le=50),
                      ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    """Most-asked visitor questions, or the questions the chatbot could NOT answer (knowledge gaps)."""
    org, since = ctx.organization_id, _since(days)
    _check_chatbot(db, org, chatbot_id)

    def in_channel(stmt):
        if channel:
            stmt = stmt.where(Message.conversation_id.in_(
                select(Conversation.id).where(Conversation.organization_id == org, Conversation.channel == channel)))
        return stmt

    if not unanswered_only:
        source = in_channel(_scope(
            select(Message.content.label("question"), Message.created_at.label("asked_at"))
            .where(Message.role == MessageRole.USER, Message.created_at >= since), Message, org, chatbot_id)).subquery()
    else:
        # The question a reply answers is the message just before it in the same conversation.
        window = dict(partition_by=Message.conversation_id, order_by=Message.created_at)
        paired = in_channel(_scope(select(
            Message.role.label("role"), Message.status.label("status"), Message.created_at.label("asked_at"),
            func.lag(Message.content).over(**window).label("question"),
            func.lag(Message.role).over(**window).label("question_role"),
        ).where(Message.created_at >= since), Message, org, chatbot_id)).subquery()
        source = select(paired.c.question, paired.c.asked_at).where(
            paired.c.role == MessageRole.ASSISTANT, paired.c.status == MessageStatus.UNANSWERED,
            paired.c.question_role == MessageRole.USER).subquery()

    key = _normalized(source.c.question).label("q")
    rows = db.execute(
        select(key, func.max(source.c.question).label("example"), func.count().label("n"),
               func.max(source.c.asked_at).label("last"))
        .group_by(key)
        .order_by(func.count().desc(), func.max(source.c.asked_at).desc())
        .limit(limit)
    ).all()
    return [{"question": r.example, "count": r.n, "last_asked_at": r.last} for r in rows if r.q]
