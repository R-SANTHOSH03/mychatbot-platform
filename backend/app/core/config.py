from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (.env). Never hardcode secrets."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "MYCHATBOT Platform API"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = "postgresql+psycopg://mychatbot:mychatbot@localhost:5432/mychatbot"
    QDRANT_URL: str = "http://localhost:6333"

    JWT_SECRET_KEY: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 8
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30

    # Comma-separated list of dashboard origins allowed to call the API
    CORS_ORIGINS: str = "http://localhost:3000"

    # Initial platform super admin (created on first startup if missing)
    SUPERADMIN_EMAIL: str = "superadmin@mychatbot.local"
    SUPERADMIN_PASSWORD: str = "ChangeMe123!"

    # ---------- Phase 3: Knowledge base ----------
    # Gemini key stays on the server only. Never send it to the browser or widget.
    GEMINI_API_KEY: str = ""
    # Embedding model is separate from the chat model. Indexing and search MUST use the
    # same model + dimension. Changing either requires re-processing all documents.
    # Check Google's current docs for available embedding models.
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIM: int = 768
    EMBED_BATCH_SIZE: int = 50

    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION: str = "knowledge_chunks"

    UPLOAD_DIR: str = "./data/uploads"
    MAX_UPLOAD_MB: int = 10
    MAX_PDF_PAGES: int = 500
    MAX_DOCUMENTS_PER_CHATBOT: int = 50
    MAX_CHUNKS_PER_DOCUMENT: int = 2000

    CHUNK_SIZE: int = 1000      # characters (~250 tokens)
    CHUNK_OVERLAP: int = 150    # characters shared between neighbouring chunks
    RETRIEVAL_TOP_K: int = 5
    RETRIEVAL_MIN_SCORE: float = 0.0  # tune in Phase 4 after testing real documents

    # ---------- Phase 4: AI chat engine ----------
    # Chat (answer-generation) model, separate from EMBEDDING_MODEL.
    # Check Google's current model list before changing it.
    CHAT_MODEL: str = "gemini-2.5-flash-lite"
    # "" = model default | "0" = thinking off (Flash models; faster + cheaper) | "-1" = dynamic | N = token budget.
    # Some models (e.g. Pro) do not accept "0": set "" or a positive budget for them.
    CHAT_THINKING_BUDGET: str = "0"
    AI_TIMEOUT_SECONDS: int = 60
    CHAT_MAX_MESSAGE_CHARS: int = 2000
    CHAT_MAX_CONTEXT_CHARS: int = 12000  # max knowledge text sent to the model per question
    CHAT_MAX_MESSAGES_PER_CONVERSATION: int = 200

    # ---------- Phase 5: Website widget ----------
    WIDGET_SESSION_TTL_MINUTES: int = 720
    WIDGET_RATE_LIMIT_PER_MINUTE: int = 20   # chat messages per visitor IP per chatbot
    WIDGET_RATE_LIMIT_PER_HOUR: int = 200    # chat messages per visitor IP
    WIDGET_SESSIONS_PER_MINUTE: int = 60     # config / session / history requests per IP
    TRUST_PROXY_HEADERS: bool = False        # True only behind a trusted reverse proxy (X-Forwarded-For)

    @field_validator("DATABASE_URL")
    @classmethod
    def _use_psycopg3_driver(cls, url: str) -> str:
        """Accept a plain connection string (e.g. copied from Neon: postgresql://...) and use the psycopg 3 driver."""
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def embeddings_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY)

    @property
    def ai_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY)

    @property
    def chat_thinking_budget(self) -> int | None:
        value = self.CHAT_THINKING_BUDGET.strip()
        return int(value) if value else None

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
