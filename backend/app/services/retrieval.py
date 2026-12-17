"""Tenant-specific knowledge retrieval. Reused by the AI chat engine in Phase 4."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import DocumentStatus, KnowledgeDocument, UsageType
from app.services.embeddings import embedding_service, estimate_tokens
from app.services.llm import record_usage
from app.services.vector_store import vector_store


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    page_number: int | None
    chunk_index: int
    score: float
    content: str


def retrieve(db: Session, organization_id: str, chatbot_id: str, query: str,
             top_k: int | None = None, min_score: float | None = None,
             conversation_id: str | None = None) -> list[RetrievedChunk]:
    """Search ONLY the given organization's chatbot knowledge.

    organization_id must come from a trusted server-side source (the logged-in user's
    record, or the chatbot's DB row in the public widget flow) - never from the client.
    """
    vector = embedding_service.embed_query(query)
    record_usage(organization_id=organization_id, chatbot_id=chatbot_id, usage_type=UsageType.QUERY_EMBEDDING,
                 model=embedding_service.model, input_tokens=estimate_tokens(query), estimated=True,
                 conversation_id=conversation_id)
    hits = vector_store.search(
        organization_id, chatbot_id, vector,
        top_k=top_k or settings.RETRIEVAL_TOP_K,
        min_score=settings.RETRIEVAL_MIN_SCORE if min_score is None else min_score,
    )
    if not hits:
        return []

    # Only use documents that still exist, belong to this tenant/chatbot and are ready.
    doc_ids = {h.payload.get("document_id") for h in hits}
    ready = set(db.scalars(
        select(KnowledgeDocument.id).where(
            KnowledgeDocument.id.in_(doc_ids),
            KnowledgeDocument.organization_id == organization_id,
            KnowledgeDocument.chatbot_id == chatbot_id,
            KnowledgeDocument.status == DocumentStatus.READY,
        )
    ))
    return [
        RetrievedChunk(
            chunk_id=h.chunk_id,
            document_id=h.payload["document_id"],
            document_title=h.payload.get("document_title", ""),
            page_number=h.payload.get("page_number"),
            chunk_index=h.payload.get("chunk_index", 0),
            score=h.score,
            content=h.payload.get("content", ""),
        )
        for h in hits
        if h.payload.get("document_id") in ready
    ]
