import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Chatbot
from app.services.slug import slugify


def generate_public_id(db: Session, org_slug: str, bot_name: str) -> str:
    """Readable, unique, non-guessable public ID, e.g. `abc-education-admissions-7f3a9c`.

    The public ID only identifies a chatbot; it is NOT a secret. The backend always
    re-checks ownership, active status and allowed domain (Phase 5).
    """
    prefix = f"{slugify(org_slug)[:20]}-{slugify(bot_name)[:20]}".strip("-")
    while True:
        candidate = f"{prefix}-{secrets.token_hex(3)}"
        if not db.scalar(select(Chatbot.id).where(Chatbot.public_id == candidate)):
            return candidate
