from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SourceOut(BaseModel):
    document_id: str
    title: str
    pages: list[int] = []
    score: float


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    status: str | None
    sources: list[SourceOut] | None
    model: str | None
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    total_tokens: int
    latency_ms: int | None
    context_chunks: int
    error_code: str | None
    feedback: int | None
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    chatbot_id: str
    channel: str
    title: str
    user_id: str | None
    visitor_id: str | None
    origin: str | None
    message_count: int
    unanswered_count: int
    total_tokens: int
    last_message_at: datetime | None
    created_at: datetime


class ConversationPage(BaseModel):
    items: list[ConversationOut]
    total: int


class PlaygroundChatRequest(BaseModel):
    chatbot_id: str
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class ChatTurnOut(BaseModel):
    conversation_id: str
    user_message: MessageOut
    reply: MessageOut


class PlaygroundConfig(BaseModel):
    ai_configured: bool
    chat_model: str
    max_message_chars: int


# ---------- Public website widget (Phase 5): no internal fields (tokens, model, errors, sources) ----------

class WidgetConfigOut(BaseModel):
    public_id: str
    name: str
    welcome_message: str
    brand_color: str
    text_color: str
    position: str
    launcher_text: str
    input_placeholder: str
    avatar_url: str | None
    language: str


class WidgetSessionRequest(BaseModel):
    chatbot_id: str = Field(min_length=3, max_length=64)  # the PUBLIC chatbot ID from the script tag
    visitor_id: str | None = Field(default=None, max_length=64)
    page_url: str | None = Field(default=None, max_length=1000)


class WidgetSessionOut(BaseModel):
    token: str
    visitor_id: str
    expires_in: int
    config: WidgetConfigOut


class WidgetChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=36)


class WidgetMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    status: str | None
    created_at: datetime


class WidgetChatOut(BaseModel):
    conversation_id: str
    reply: WidgetMessageOut
