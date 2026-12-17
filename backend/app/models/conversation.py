from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import IdMixin, TimestampMixin, utcnow


class ConversationChannel:
    WIDGET = "widget"          # public website widget (Phase 5)
    PLAYGROUND = "playground"  # dashboard test chat


class MessageRole:
    USER = "user"
    ASSISTANT = "assistant"


class MessageStatus:
    ANSWERED = "answered"      # answered from knowledge / small talk
    UNANSWERED = "unanswered"  # not in knowledge -> fallback message sent
    BLOCKED = "blocked"        # stopped by AI safety filters
    ERROR = "error"            # AI / retrieval failure -> friendly error sent


class Conversation(IdMixin, TimestampMixin, Base):
    """A chat session with one chatbot."""

    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_org_bot_last", "organization_id", "chatbot_id", "last_message_at"),)

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chatbot_id: Mapped[str] = mapped_column(ForeignKey("chatbots.id", ondelete="CASCADE"), index=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(20), nullable=False, default=ConversationChannel.WIDGET)
    visitor_id: Mapped[str | None] = mapped_column(String(64), index=True)  # anonymous widget visitor
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))  # playground user
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    origin: Mapped[str | None] = mapped_column(String(255))     # website domain (Phase 5)
    page_url: Mapped[str | None] = mapped_column(String(1000))  # page where the chat started (Phase 5)
    user_agent: Mapped[str | None] = mapped_column(String(500))
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unanswered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(IdMixin, Base):
    """A visitor question or a chatbot reply. AI replies record model + token usage."""

    __tablename__ = "messages"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chatbot_id: Mapped[str] = mapped_column(ForeignKey("chatbots.id", ondelete="CASCADE"), index=True, nullable=False)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str | None] = mapped_column(String(20), index=True)  # assistant messages only
    sources: Mapped[list | None] = mapped_column(JSON)
    model: Mapped[str | None] = mapped_column(String(100))
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    thinking_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    context_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(50))
    feedback: Mapped[int | None] = mapped_column(SmallInteger)  # 1 helpful / -1 not helpful (later phases)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)


class UsageType:
    CHAT = "chat"                              # Gemini answer generation
    QUERY_EMBEDDING = "query_embedding"        # embedding a visitor question for knowledge search
    DOCUMENT_EMBEDDING = "document_embedding"  # embedding uploaded documents


class UsageRecord(IdMixin, Base):
    """Usage ledger: one row per AI call. Powers analytics now and billing later.

    Stores token counts only - never prices (rates change; billing multiplies tokens by the
    current rate). Rows survive chatbot / conversation deletion (SET NULL) so company totals stay correct.
    """

    __tablename__ = "usage_records"
    __table_args__ = (Index("ix_usage_org_created", "organization_id", "created_at"),)

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chatbot_id: Mapped[str | None] = mapped_column(ForeignKey("chatbots.id", ondelete="SET NULL"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"))
    usage_type: Mapped[str] = mapped_column(String(30), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100))
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    thinking_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # embeddings: chars / 4
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
