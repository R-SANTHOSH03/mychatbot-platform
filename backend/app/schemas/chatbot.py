import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Tone = Literal["professional", "friendly", "concise", "formal"]
ResponseLength = Literal["short", "medium", "long"]
Position = Literal["bottom-right", "bottom-left"]
Language = Literal["en", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu", "auto"]

HEX = r"^#[0-9A-Fa-f]{6}$"
DOMAIN_RE = re.compile(r"^(\*\.)?(localhost|([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})$")


class ChatbotBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    welcome_message: str = Field(default="Hi! 👋 How can I help you today?", min_length=1, max_length=500)
    instructions: str = Field(default="", max_length=8000)
    language: Language = "en"

    tone: Tone = "professional"
    response_length: ResponseLength = "medium"
    temperature: float = Field(default=0.3, ge=0.0, le=1.0)
    fallback_message: str = Field(
        default="Sorry, I don't have that information. Please contact our team for help.",
        min_length=1, max_length=500,
    )
    strict_knowledge_only: bool = True
    max_history_messages: int = Field(default=6, ge=0, le=20)

    widget_title: str | None = Field(default=None, max_length=80)
    brand_color: str = Field(default="#E5D18D", pattern=HEX)
    text_color: str = Field(default="#34312B", pattern=HEX)
    position: Position = "bottom-right"
    avatar_url: str | None = Field(default=None, max_length=500)
    launcher_text: str = Field(default="Chat with us", min_length=1, max_length=40)
    input_placeholder: str = Field(default="Type your question…", min_length=1, max_length=80)


class ChatbotCreate(ChatbotBase):
    pass


class ChatbotUpdate(BaseModel):
    """All fields optional: only the sent fields are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    welcome_message: str | None = Field(default=None, min_length=1, max_length=500)
    instructions: str | None = Field(default=None, max_length=8000)
    language: Language | None = None
    tone: Tone | None = None
    response_length: ResponseLength | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=1.0)
    fallback_message: str | None = Field(default=None, min_length=1, max_length=500)
    strict_knowledge_only: bool | None = None
    max_history_messages: int | None = Field(default=None, ge=0, le=20)
    widget_title: str | None = Field(default=None, min_length=1, max_length=80)
    brand_color: str | None = Field(default=None, pattern=HEX)
    text_color: str | None = Field(default=None, pattern=HEX)
    position: Position | None = None
    avatar_url: str | None = Field(default=None, max_length=500)
    launcher_text: str | None = Field(default=None, min_length=1, max_length=40)
    input_placeholder: str | None = Field(default=None, min_length=1, max_length=80)


# Fields that may be set to null; every other null in an update is ignored.
NULLABLE_FIELDS = {"description", "avatar_url"}


class ChatbotStatusUpdate(BaseModel):
    is_active: bool


class ChatbotDomainOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    domain: str
    created_at: datetime


class ChatbotDomainCreate(BaseModel):
    domain: str = Field(min_length=3, max_length=255)

    @field_validator("domain")
    @classmethod
    def normalize(cls, v: str) -> str:
        d = v.strip().lower()
        d = re.sub(r"^[a-z]+://", "", d)   # drop scheme
        d = d.split("/")[0].split("?")[0]   # drop path / query
        d = d.split(":")[0]                 # drop port
        if d.startswith("www."):
            d = d[4:]
        if not DOMAIN_RE.match(d):
            raise ValueError("Enter a valid domain, e.g. abc-education.com or *.abc-education.com")
        return d


class ChatbotOut(ChatbotBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    public_id: str
    organization_id: str
    widget_title: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    domains: list[ChatbotDomainOut] = []


class ChatbotListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    public_id: str
    name: str
    description: str | None
    language: str
    is_active: bool
    brand_color: str
    created_at: datetime
    updated_at: datetime
    domain_count: int = 0
