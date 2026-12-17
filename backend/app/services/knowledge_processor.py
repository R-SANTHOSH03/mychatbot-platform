"""Document processing pipeline: read file -> extract text -> chunk -> embed -> store.

Runs as a FastAPI background task (Phase 3). For production scale, move this to a job
queue (e.g. Celery / RQ / Arq) so processing survives restarts and can run on workers.
"""

import logging

from sqlalchemy import delete, select, update

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import DocumentChunk, DocumentStatus, KnowledgeDocument, UsageType
from app.models.base import new_id, utcnow
from app.services import storage
from app.services.chunking import chunk_sections
from app.services.embeddings import embedding_service, estimate_tokens
from app.services.extraction import ProcessingError, extract_sections
from app.services.llm import record_usage
from app.services.vector_store import VectorPoint, vector_store

logger = logging.getLogger("mychatbot.knowledge")


def process_document(document_id: str) -> None:
    with SessionLocal() as db:
        doc = db.get(KnowledgeDocument, document_id)
        if doc is None:
            return
        org_id, bot_id = doc.organization_id, doc.chatbot_id
        doc.status = DocumentStatus.PROCESSING
        doc.error_message = None
        db.commit()

        try:
            data = storage.read_document(doc.storage_path)
            sections, page_count = extract_sections(doc.file_type, data)
            chunks = chunk_sections(sections, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
            if not chunks:
                raise ProcessingError("No readable text was found in this document.")
            if len(chunks) > settings.MAX_CHUNKS_PER_DOCUMENT:
                raise ProcessingError(
                    f"Document is too large ({len(chunks)} chunks; limit {settings.MAX_CHUNKS_PER_DOCUMENT}). Split it into smaller files."
                )

            vectors = embedding_service.embed_documents([c.text for c in chunks])
            record_usage(organization_id=org_id, chatbot_id=bot_id, usage_type=UsageType.DOCUMENT_EMBEDDING,
                         model=embedding_service.model, estimated=True,
                         input_tokens=sum(estimate_tokens(c.text) for c in chunks))

            # Replace any previous chunks (re-processing)
            vector_store.delete(org_id, bot_id, doc.id)
            db.execute(delete(DocumentChunk).where(
                DocumentChunk.document_id == doc.id, DocumentChunk.organization_id == org_id
            ))

            rows: list[DocumentChunk] = []
            points: list[VectorPoint] = []
            for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
                chunk_id = new_id()
                rows.append(DocumentChunk(
                    id=chunk_id, organization_id=org_id, chatbot_id=bot_id, document_id=doc.id,
                    chunk_index=index, page_number=chunk.page_number, content=chunk.text,
                    char_count=len(chunk.text), token_estimate=estimate_tokens(chunk.text),
                ))
                points.append(VectorPoint(chunk_id=chunk_id, vector=vector, payload={
                    "organization_id": org_id,
                    "chatbot_id": bot_id,
                    "document_id": doc.id,
                    "chunk_id": chunk_id,
                    "chunk_index": index,
                    "page_number": chunk.page_number,
                    "document_title": doc.title,
                    "content": chunk.text,
                }))
            db.add_all(rows)
            db.flush()

            # The document may have been deleted while we were embedding.
            if db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.id == doc.id)) is None:
                db.rollback()
                return

            vector_store.upsert(points)

            total_chars = sum(len(c.text) for c in chunks)
            doc.status = DocumentStatus.READY
            doc.page_count = page_count
            doc.char_count = total_chars
            doc.chunk_count = len(chunks)
            doc.token_estimate = max(1, total_chars // 4)
            doc.embedding_model = embedding_service.model
            doc.embedding_dim = embedding_service.dim
            doc.processed_at = utcnow()
            db.commit()
            logger.info("Document %s ready: %s chunks", doc.id, len(chunks))

        except Exception as exc:
            db.rollback()
            message = str(exc) if isinstance(exc, ProcessingError) else "Processing failed. Please try again."
            if not isinstance(exc, ProcessingError):
                logger.exception("Processing failed for document %s", document_id)
            try:
                vector_store.delete(org_id, bot_id, document_id)
            except Exception:
                logger.warning("Could not clean vectors for document %s", document_id)
            db.execute(
                update(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
                .values(status=DocumentStatus.FAILED, error_message=message[:1000], chunk_count=0, updated_at=utcnow())
            )
            db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
            db.commit()


def recover_interrupted_documents() -> None:
    """Background tasks are lost on restart; mark stuck documents so users can reprocess them."""
    with SessionLocal() as db:
        db.execute(
            update(KnowledgeDocument)
            .where(KnowledgeDocument.status.in_(DocumentStatus.ACTIVE))
            .values(status=DocumentStatus.FAILED,
                    error_message="Processing was interrupted by a server restart. Click Reprocess.",
                    updated_at=utcnow())
        )
        db.commit()
