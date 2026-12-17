import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from app import models  # noqa: F401  (registers all tables)
from app.api.routes import (
    admin,
    analytics,
    auth,
    chatbots,
    conversations,
    knowledge,
    organizations,
    playground,
    users,
    widget,
)
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User, UserRole
from app.services.knowledge_processor import recover_interrupted_documents
from app.services.vector_store import vector_store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mychatbot")


def init_db() -> None:
    """Create the first super admin. Tables are managed by Prisma migrations (backend/prisma), not here."""
    with SessionLocal() as db:
        email = settings.SUPERADMIN_EMAIL.lower()
        if not db.scalar(select(User.id).where(User.email == email)):
            db.add(User(
                organization_id=None,
                email=email,
                full_name="Platform Super Admin",
                password_hash=hash_password(settings.SUPERADMIN_PASSWORD),
                role=UserRole.SUPER_ADMIN,
            ))
            db.commit()
            logger.info("Created super admin %s", email)


def init_vector_store() -> None:
    try:
        vector_store.ensure_collection()
    except RuntimeError:
        raise  # dimension mismatch: refuse to start with a broken configuration
    except Exception as exc:
        logger.warning("Qdrant not reachable at startup (%s). Will retry on first use.", exc)
    if not settings.ai_configured:
        logger.warning("GEMINI_API_KEY is not set: documents cannot be processed and chatbots cannot answer.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    recover_interrupted_documents()
    init_vector_store()
    yield


app = FastAPI(title=settings.APP_NAME, version="0.6.0 (Phase 6)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def widget_cors(request: Request, call_next):
    """The public widget API is called from customers' websites (any origin).
    Security there comes from domain checks, session tokens and rate limits (routes/widget.py), not CORS."""
    if not request.url.path.startswith("/api/widget/"):
        return await call_next(request)
    response = Response(status_code=204) if request.method == "OPTIONS" else await call_next(request)
    origin = request.headers.get("origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        response.headers["Access-Control-Max-Age"] = "600"
        response.headers["Vary"] = "Origin"
    return response


app.include_router(auth.router)
app.include_router(organizations.router)
app.include_router(users.router)
app.include_router(chatbots.router)
app.include_router(knowledge.router)
app.include_router(playground.router)
app.include_router(conversations.router)
app.include_router(analytics.router)
app.include_router(widget.router)
app.include_router(admin.router)


@app.get("/api/health", tags=["system"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    qdrant = "ok"
    try:
        vector_store.client.get_collections()
    except Exception:
        qdrant = "unavailable"
    return {
        "status": "ok",
        "database": "ok",
        "vector_db": qdrant,
        "embeddings_configured": settings.embeddings_configured,
        "chat_model": settings.CHAT_MODEL,
    }
