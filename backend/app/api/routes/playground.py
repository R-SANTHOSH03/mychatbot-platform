"""Dashboard test chat: company users try their chatbot with the real RAG engine before going live."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_tenant
from app.core.config import settings
from app.core.database import get_db
from app.models import Chatbot, ConversationChannel
from app.schemas.chat import ChatTurnOut, MessageOut, PlaygroundChatRequest, PlaygroundConfig
from app.services.chat_engine import ChatInputError, run_chat_turn

router = APIRouter(prefix="/api/playground", tags=["playground"])


@router.get("/config", response_model=PlaygroundConfig)
def playground_config(_: TenantContext = Depends(get_tenant)):
    return PlaygroundConfig(
        ai_configured=settings.ai_configured,
        chat_model=settings.CHAT_MODEL,
        max_message_chars=settings.CHAT_MAX_MESSAGE_CHARS,
    )


@router.post("/chat", response_model=ChatTurnOut)
def playground_chat(body: PlaygroundChatRequest, ctx: TenantContext = Depends(get_tenant),
                    db: Session = Depends(get_db)):
    # Inactive chatbots can still be tested here; the public widget (Phase 5) rejects them.
    bot = db.scalar(select(Chatbot).where(Chatbot.id == body.chatbot_id, Chatbot.organization_id == ctx.organization_id))
    if bot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chatbot not found")
    try:
        turn = run_chat_turn(
            db, chatbot=bot, organization_name=ctx.organization.name, text=body.message,
            channel=ConversationChannel.PLAYGROUND, conversation_id=body.conversation_id, user_id=ctx.user.id,
        )
    except ChatInputError as exc:
        raise HTTPException(exc.status_code, str(exc))
    return ChatTurnOut(
        conversation_id=turn.conversation.id,
        user_message=MessageOut.model_validate(turn.user_message),
        reply=MessageOut.model_validate(turn.reply),
    )
