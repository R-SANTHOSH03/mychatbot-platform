"""RAG chat engine: the single place where a visitor message becomes an AI answer.

Used by the dashboard playground now and by the public website widget in Phase 5.
Tenant safety: organization_id always comes from the chatbot's own DB row, never from the client.
"""

import logging
import re
import time
from dataclasses import dataclass, field

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    Chatbot,
    Conversation,
    DocumentStatus,
    KnowledgeDocument,
    Message,
    MessageRole,
    MessageStatus,
    UsageType,
)
from app.models.base import utcnow
from app.services.llm import LLMError, generate, record_usage
from app.services.prompting import (
    build_contents,
    build_knowledge_block,
    build_retrieval_query,
    build_system_instruction,
    max_output_tokens,
)
from app.services.retrieval import RetrievedChunk, retrieve

logger = logging.getLogger("mychatbot.chat")

ERROR_REPLY = "Sorry, I'm having trouble answering right now. Please try again in a moment."
BLOCKED_REPLY = "Sorry, I can't help with that request. Please ask something else or contact our team."
NO_ANSWER_RE = re.compile(r"\[*\s*NO_ANSWER\s*\]*")


class ChatInputError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class ReplyDraft:
    content: str
    status: str
    sources: list[dict] | None = None
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    total_tokens: int = 0
    context_chunks: int = 0
    error_code: str | None = None


@dataclass
class ChatTurn:
    conversation: Conversation
    user_message: Message
    reply: Message
    extra: dict = field(default_factory=dict)


def _load_history(db: Session, conv: Conversation, limit: int) -> list[Message]:
    if limit <= 0:
        return []
    rows = db.scalars(
        select(Message)
        .where(
            Message.conversation_id == conv.id,
            Message.organization_id == conv.organization_id,
            or_(Message.status.is_(None), Message.status != MessageStatus.ERROR),
        )
        .order_by(Message.created_at.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def _sources(chunks: list[RetrievedChunk]) -> list[dict]:
    by_doc: dict[str, dict] = {}
    for c in chunks:
        entry = by_doc.setdefault(c.document_id, {"document_id": c.document_id, "title": c.document_title,
                                                  "pages": [], "score": 0.0})
        if c.page_number and c.page_number not in entry["pages"]:
            entry["pages"].append(c.page_number)
        entry["score"] = max(entry["score"], round(c.score, 4))
    for entry in by_doc.values():
        entry["pages"].sort()
    return sorted(by_doc.values(), key=lambda e: e["score"], reverse=True)


def _generate_reply(db: Session, bot: Chatbot, organization_name: str, text: str,
                    history: list[Message], conversation_id: str) -> ReplyDraft:
    if not settings.ai_configured:
        return ReplyDraft(ERROR_REPLY, MessageStatus.ERROR, error_code="ai_not_configured")

    # 1. Retrieve ONLY this organization's + this chatbot's knowledge
    chunks: list[RetrievedChunk] = []
    has_knowledge = db.scalar(
        select(KnowledgeDocument.id).where(
            KnowledgeDocument.organization_id == bot.organization_id,
            KnowledgeDocument.chatbot_id == bot.id,
            KnowledgeDocument.status == DocumentStatus.READY,
        ).limit(1)
    ) is not None
    if has_knowledge:
        try:
            chunks = retrieve(db, bot.organization_id, bot.id, build_retrieval_query(text, history),
                              conversation_id=conversation_id)
        except Exception:
            logger.exception("Retrieval failed for chatbot %s", bot.id)
            return ReplyDraft(ERROR_REPLY, MessageStatus.ERROR, error_code="retrieval_failed")
    knowledge_block, used = build_knowledge_block(chunks, settings.CHAT_MAX_CONTEXT_CHARS)

    # 2. Generate with chatbot-specific instructions and behaviour
    try:
        result = generate(
            system_instruction=build_system_instruction(bot, organization_name),
            contents=build_contents(history, knowledge_block, text),
            temperature=bot.temperature,
            max_output_tokens=max_output_tokens(bot, settings.chat_thinking_budget),
        )
    except LLMError as exc:
        return ReplyDraft(ERROR_REPLY, MessageStatus.ERROR, error_code=exc.code, context_chunks=len(used))
    except Exception:
        logger.exception("Unexpected AI failure for chatbot %s", bot.id)
        return ReplyDraft(ERROR_REPLY, MessageStatus.ERROR, error_code="ai_unavailable", context_chunks=len(used))

    usage = dict(model=result.model, input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                 thinking_tokens=result.thinking_tokens, total_tokens=result.total_tokens, context_chunks=len(used))
    # Usage ledger (blocked replies cost tokens too)
    record_usage(organization_id=bot.organization_id, chatbot_id=bot.id, usage_type=UsageType.CHAT,
                 model=result.model, input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                 thinking_tokens=result.thinking_tokens, total_tokens=result.total_tokens,
                 conversation_id=conversation_id)

    # 3. Handle blocked / unanswered / answered
    if result.blocked:
        return ReplyDraft(BLOCKED_REPLY, MessageStatus.BLOCKED, **usage)
    answer = result.text.strip()
    if not answer or NO_ANSWER_RE.search(answer):
        return ReplyDraft(bot.fallback_message, MessageStatus.UNANSWERED, **usage)
    if result.truncated:
        answer += "…"
    return ReplyDraft(answer, MessageStatus.ANSWERED, sources=_sources(used) or None, **usage)


def run_chat_turn(db: Session, *, chatbot: Chatbot, organization_name: str, text: str, channel: str,
                  conversation_id: str | None = None, user_id: str | None = None, visitor_id: str | None = None,
                  origin: str | None = None, page_url: str | None = None, user_agent: str | None = None) -> ChatTurn:
    text = (text or "").strip()
    if not text:
        raise ChatInputError(400, "Message is empty")
    if len(text) > settings.CHAT_MAX_MESSAGE_CHARS:
        raise ChatInputError(400, f"Message is too long (max {settings.CHAT_MAX_MESSAGE_CHARS} characters)")
    org_id = chatbot.organization_id  # trusted: from the chatbot's DB row

    if conversation_id:
        conv = db.scalar(select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == org_id,
            Conversation.chatbot_id == chatbot.id,
            Conversation.channel == channel,
        ))
        if conv is None or (visitor_id is not None and conv.visitor_id != visitor_id):
            raise ChatInputError(404, "Conversation not found")
        if conv.message_count >= settings.CHAT_MAX_MESSAGES_PER_CONVERSATION:
            raise ChatInputError(400, "This conversation is too long. Please start a new conversation.")
    else:
        conv = Conversation(
            organization_id=org_id, chatbot_id=chatbot.id, channel=channel, user_id=user_id, visitor_id=visitor_id,
            title=text[:200], origin=origin, page_url=(page_url or None) and page_url[:1000],
            user_agent=(user_agent or None) and user_agent[:500], last_message_at=utcnow(),
        )
        db.add(conv)
        db.flush()

    history = _load_history(db, conv, chatbot.max_history_messages)

    user_msg = Message(organization_id=org_id, chatbot_id=chatbot.id, conversation_id=conv.id,
                       role=MessageRole.USER, content=text)
    db.add(user_msg)
    db.commit()  # save the question before the (slow) AI call; frees the DB connection meanwhile

    started = time.monotonic()
    draft = _generate_reply(db, chatbot, organization_name, text, history, conv.id)
    latency_ms = int((time.monotonic() - started) * 1000)

    reply = Message(
        organization_id=org_id, chatbot_id=chatbot.id, conversation_id=conv.id, role=MessageRole.ASSISTANT,
        content=draft.content, status=draft.status, sources=draft.sources, model=draft.model,
        input_tokens=draft.input_tokens, output_tokens=draft.output_tokens, thinking_tokens=draft.thinking_tokens,
        total_tokens=draft.total_tokens, latency_ms=latency_ms, context_chunks=draft.context_chunks,
        error_code=draft.error_code,
    )
    db.add(reply)
    now = utcnow()
    db.execute(
        update(Conversation)
        .where(Conversation.id == conv.id, Conversation.organization_id == org_id)
        .values(
            message_count=Conversation.message_count + 2,
            unanswered_count=Conversation.unanswered_count + (1 if draft.status == MessageStatus.UNANSWERED else 0),
            total_tokens=Conversation.total_tokens + draft.total_tokens,
            last_message_at=now,
            updated_at=now,
        )
    )
    db.commit()
    db.refresh(conv)
    if draft.status == MessageStatus.ERROR:
        logger.warning("Chat reply error for chatbot %s: %s", chatbot.id, draft.error_code)
    return ChatTurn(conversation=conv, user_message=user_msg, reply=reply)
