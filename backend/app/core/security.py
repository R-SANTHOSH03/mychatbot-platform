import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.config import settings


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: str, organization_id: str | None, role: str) -> str:
    """JWT carries identity only. Tenant scope is always re-checked against the DB."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "org": organization_id,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


def generate_reset_token() -> tuple[str, str]:
    """Returns (raw_token_for_user, sha256_hash_to_store). Only the hash is stored."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


WIDGET_AUDIENCE = "mychatbot-widget"


def create_widget_token(*, chatbot_id: str, organization_id: str, host: str, visitor_id: str,
                        page_url: str | None) -> str:
    """Short-lived public widget session. It carries an audience claim, so it can never be
    accepted as a dashboard login token (and dashboard tokens are rejected by the widget)."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "aud": WIDGET_AUDIENCE,
        "bot": chatbot_id,
        "org": organization_id,
        "host": host,
        "vid": visitor_id,
        "url": (page_url or "")[:500],
        "iat": now,
        "exp": now + timedelta(minutes=settings.WIDGET_SESSION_TTL_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_widget_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM], audience=WIDGET_AUDIENCE)
