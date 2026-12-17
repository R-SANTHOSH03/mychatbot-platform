"""Public website-widget API (Phase 5). No user login: security comes from

1. the chatbot's DB row (never an organization_id sent by the browser),
2. active-status checks for chatbot + organization,
3. allowed-domain checks (browser Origin header) before a session is issued,
4. a short-lived signed session token bound to chatbot + organization + website + visitor,
5. per-IP rate limits.
CORS is not used as security; it only lets browsers read the responses.
"""

import re
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from urllib.parse import urlsplit

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_widget_token, decode_widget_token
from app.models import Chatbot, Conversation, ConversationChannel, Message, Organization
from app.schemas.chat import (
    WidgetChatOut,
    WidgetChatRequest,
    WidgetConfigOut,
    WidgetMessageOut,
    WidgetSessionOut,
    WidgetSessionRequest,
)
from app.services.chat_engine import ChatInputError, run_chat_turn

router = APIRouter(prefix="/api/widget", tags=["widget"])

VISITOR_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")


# ---------- rate limiting (in-memory, per process; use Redis when running several instances) ----------

class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 50_000:  # drop idle keys
                for k in [k for k, q in self._hits.items() if not q or q[-1] < now - 3600]:
                    del self._hits[k]
            q = self._hits[key]
            while q and q[0] <= now - window_seconds:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


limiter = RateLimiter()


def _client_ip(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _limit(request: Request, bucket: str, limit: int, window: int) -> None:
    if not limiter.allow(f"{bucket}:{_client_ip(request)}", limit, window):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please wait a moment and try again.")


# ---------- domain validation ----------

def _normalize_host(host: str) -> str:
    host = host.lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def host_allowed(host: str, domains: list[str]) -> bool:
    host = _normalize_host(host)
    for domain in domains:
        if domain.startswith("*."):
            base = domain[2:]
            if host == base or host.endswith("." + base):
                return True
        elif host == domain:
            return True
    return False


def _request_host(request: Request) -> str:
    """Website host from the browser-controlled Origin (or Referer) header."""
    source = request.headers.get("origin")
    if not source or source == "null":
        source = request.headers.get("referer")
    if not source or source == "null":
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Website could not be identified. Open the page from a web server (http/https), not as a local file.")
    try:
        host = urlsplit(source).hostname
    except ValueError:
        host = None
    if not host:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Website could not be identified.")
    return host


def _load_public_chatbot(db: Session, public_id: str, host: str) -> tuple[Chatbot, Organization]:
    bot = db.scalar(select(Chatbot).options(selectinload(Chatbot.domains)).where(Chatbot.public_id == public_id))
    org = db.get(Organization, bot.organization_id) if bot else None
    if bot is None or org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chatbot not found")
    if not bot.is_active or not org.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This chatbot is currently unavailable.")
    if not host_allowed(host, [d.domain for d in bot.domains]):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            f"This website ({_normalize_host(host)}) is not allowed to use this chatbot. "
                            "Add it under Allowed websites in the dashboard.")
    return bot, org


def _config(bot: Chatbot) -> WidgetConfigOut:
    return WidgetConfigOut(
        public_id=bot.public_id, name=bot.widget_title or bot.name, welcome_message=bot.welcome_message,
        brand_color=bot.brand_color, text_color=bot.text_color, position=bot.position,
        launcher_text=bot.launcher_text, input_placeholder=bot.input_placeholder,
        avatar_url=bot.avatar_url, language=bot.language,
    )


# ---------- widget session (token) ----------

@dataclass
class WidgetSession:
    chatbot_id: str
    organization_id: str
    host: str
    visitor_id: str
    page_url: str | None


def get_widget_session(request: Request) -> WidgetSession:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing widget session")
    try:
        p = decode_widget_token(auth[7:].strip())
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Widget session expired")
    return WidgetSession(chatbot_id=p["bot"], organization_id=p["org"], host=p["host"],
                         visitor_id=p["vid"], page_url=p.get("url") or None)


def _session_chatbot(db: Session, s: WidgetSession) -> tuple[Chatbot, Organization]:
    """Re-check on every request, so deactivating a bot or removing a domain takes effect immediately."""
    bot = db.scalar(select(Chatbot).options(selectinload(Chatbot.domains)).where(
        Chatbot.id == s.chatbot_id, Chatbot.organization_id == s.organization_id
    ))
    org = db.get(Organization, s.organization_id)
    if bot is None or org is None or not bot.is_active or not org.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This chatbot is currently unavailable.")
    if not host_allowed(s.host, [d.domain for d in bot.domains]):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This website is no longer allowed to use this chatbot.")
    return bot, org


# ---------- endpoints ----------

@router.get("/config/{public_id}", response_model=WidgetConfigOut)
def widget_config(public_id: str, request: Request, db: Session = Depends(get_db)):
    _limit(request, "widget-config", settings.WIDGET_SESSIONS_PER_MINUTE, 60)
    bot, _ = _load_public_chatbot(db, public_id, _request_host(request))
    return _config(bot)


@router.post("/session", response_model=WidgetSessionOut)
def widget_session(body: WidgetSessionRequest, request: Request, db: Session = Depends(get_db)):
    _limit(request, "widget-session", settings.WIDGET_SESSIONS_PER_MINUTE, 60)
    host = _request_host(request)
    bot, org = _load_public_chatbot(db, body.chatbot_id, host)
    visitor_id = body.visitor_id if body.visitor_id and VISITOR_ID_RE.match(body.visitor_id) else str(uuid.uuid4())
    token = create_widget_token(chatbot_id=bot.id, organization_id=org.id, host=_normalize_host(host),
                                visitor_id=visitor_id, page_url=body.page_url)
    return WidgetSessionOut(token=token, visitor_id=visitor_id,
                            expires_in=settings.WIDGET_SESSION_TTL_MINUTES * 60, config=_config(bot))


@router.post("/chat", response_model=WidgetChatOut)
def widget_chat(body: WidgetChatRequest, request: Request,
                session: WidgetSession = Depends(get_widget_session), db: Session = Depends(get_db)):
    _limit(request, f"widget-chat:{session.chatbot_id}", settings.WIDGET_RATE_LIMIT_PER_MINUTE, 60)
    _limit(request, "widget-chat-hour", settings.WIDGET_RATE_LIMIT_PER_HOUR, 3600)
    bot, org = _session_chatbot(db, session)
    try:
        turn = run_chat_turn(
            db, chatbot=bot, organization_name=org.name, text=body.message, channel=ConversationChannel.WIDGET,
            conversation_id=body.conversation_id, visitor_id=session.visitor_id, origin=session.host,
            page_url=session.page_url, user_agent=request.headers.get("user-agent"),
        )
    except ChatInputError as exc:
        raise HTTPException(exc.status_code, str(exc))
    return WidgetChatOut(conversation_id=turn.conversation.id, reply=WidgetMessageOut.model_validate(turn.reply))


@router.get("/messages", response_model=list[WidgetMessageOut])
def widget_messages(request: Request, conversation_id: str = Query(...),
                    session: WidgetSession = Depends(get_widget_session), db: Session = Depends(get_db)):
    """Restores the visitor's own conversation after a page change."""
    _limit(request, "widget-messages", settings.WIDGET_SESSIONS_PER_MINUTE, 60)
    _session_chatbot(db, session)
    conv = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.organization_id == session.organization_id,
        Conversation.chatbot_id == session.chatbot_id,
        Conversation.visitor_id == session.visitor_id,
        Conversation.channel == ConversationChannel.WIDGET,
    ))
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id, Message.organization_id == session.organization_id)
        .order_by(Message.created_at.desc())
        .limit(100)
    ).all()
    return list(reversed(rows))
