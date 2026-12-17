from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    chatbot_id: str
    title: str
    original_filename: str
    file_type: str
    file_size: int
    status: str
    error_message: str | None
    page_count: int | None
    char_count: int
    chunk_count: int
    token_estimate: int
    embedding_model: str | None
    processed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TextKnowledgeCreate(BaseModel):
    chatbot_id: str
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=20, max_length=200_000)


class DocumentChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    chunk_index: int
    page_number: int | None
    content: str
    char_count: int


class ChunkPage(BaseModel):
    total: int
    items: list[DocumentChunkOut]


class KnowledgeSearchRequest(BaseModel):
    chatbot_id: str
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class KnowledgeSearchResult(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    page_number: int | None
    chunk_index: int
    score: float
    content: str


class KnowledgeConfig(BaseModel):
    embeddings_configured: bool
    embedding_model: str
    max_upload_mb: int
    max_documents_per_chatbot: int
    allowed_extensions: list[str]
