# Import every model here so Base.metadata knows all tables.
from app.models.audit_log import AuditLog
from app.models.chatbot import Chatbot, ChatbotDomain
from app.models.conversation import (
    Conversation,
    ConversationChannel,
    Message,
    MessageRole,
    MessageStatus,
    UsageRecord,
    UsageType,
)
from app.models.knowledge import DocumentChunk, DocumentStatus, KnowledgeDocument
from app.models.organization import Organization
from app.models.user import PasswordResetToken, User, UserRole

__all__ = [
    "AuditLog",
    "Chatbot",
    "ChatbotDomain",
    "Conversation",
    "ConversationChannel",
    "DocumentChunk",
    "DocumentStatus",
    "KnowledgeDocument",
    "Message",
    "MessageRole",
    "MessageStatus",
    "Organization",
    "PasswordResetToken",
    "UsageRecord",
    "UsageType",
    "User",
    "UserRole",
]
