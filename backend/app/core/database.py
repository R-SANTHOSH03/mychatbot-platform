from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

# Neon: the "-pooler" host is PgBouncer (no server-side prepared statements) and idle databases sleep,
# so check connections before use and recycle them regularly.
_connect_args = {"prepare_threshold": None} if "-pooler" in settings.DATABASE_URL else {}
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, pool_recycle=300, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
