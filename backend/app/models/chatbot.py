from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import IdMixin, TimestampMixin


class Chatbot(IdMixin, TimestampMixin, Base):
    """A company's chatbot. `public_id` is the non-secret ID used by the website widget."""

    __tablename__ = "chatbots"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    # General
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    welcome_message: Mapped[str] = mapped_column(String(500), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Response behavior
    tone: Mapped[str] = mapped_column(String(30), nullable=False, default="professional")
    response_length: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.3)
    fallback_message: Mapped[str] = mapped_column(String(500), nullable=False)
    strict_knowledge_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_history_messages: Mapped[int] = mapped_column(Integer, nullable=False, default=6)

    # Appearance (widget)
    widget_title: Mapped[str] = mapped_column(String(80), nullable=False)
    brand_color: Mapped[str] = mapped_column(String(7), nullable=False, default="#E5D18D")
    text_color: Mapped[str] = mapped_column(String(7), nullable=False, default="#34312B")
    position: Mapped[str] = mapped_column(String(20), nullable=False, default="bottom-right")
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    launcher_text: Mapped[str] = mapped_column(String(40), nullable=False, default="Chat with us")
    input_placeholder: Mapped[str] = mapped_column(String(80), nullable=False, default="Type your question…")

    domains = relationship("ChatbotDomain", back_populates="chatbot", cascade="all, delete-orphan")


class ChatbotDomain(IdMixin, TimestampMixin, Base):
    """Website domains allowed to load a chatbot's widget (enforced in Phase 5)."""

    __tablename__ = "chatbot_domains"
    __table_args__ = (UniqueConstraint("chatbot_id", "domain", name="uq_chatbot_domain"),)

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chatbot_id: Mapped[str] = mapped_column(ForeignKey("chatbots.id", ondelete="CASCADE"), index=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)

    chatbot = relationship("Chatbot", back_populates="domains")
