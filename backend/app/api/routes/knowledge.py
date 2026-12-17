"""Knowledge base (Phase 3). Every query is scoped to the caller's organization."""

import hashlib
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_tenant, require_org_admin
from app.core.config import settings
from app.core.database import get_db
from app.models import Chatbot, DocumentChunk, DocumentStatus, KnowledgeDocument
from app.models.base import new_id
from app.schemas import MessageResponse
from app.schemas.knowledge import (
    ChunkPage,
    KnowledgeConfig,
    KnowledgeDocumentOut,
    KnowledgeSearchRequest,
    KnowledgeSearchResult,
    TextKnowledgeCreate,
)
from app.services import storage
from app.services.audit import log_event
from app.services.extraction import ALLOWED_EXTENSIONS, ProcessingError, detect_file_type
from app.services.knowledge_processor import process_document
from app.services.retrieval import retrieve
from app.services.vector_store import vector_store

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])
logger = logging.getLogger("mychatbot.knowledge")


# ---------- helpers ----------

def _get_org_chatbot(db: Session, ctx: TenantContext, chatbot_id: str) -> Chatbot:
    bot = db.scalar(select(Chatbot).where(Chatbot.id == chatbot_id, Chatbot.organization_id == ctx.organization_id))
    if bot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chatbot not found")
    return bot


def _get_org_document(db: Session, ctx: TenantContext, document_id: str) -> KnowledgeDocument:
    doc = db.scalar(select(KnowledgeDocument).where(
        KnowledgeDocument.id == document_id, KnowledgeDocument.organization_id == ctx.organization_id
    ))
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


def _check_document_limit(db: Session, ctx: TenantContext, chatbot_id: str) -> None:
    count = db.scalar(select(func.count()).select_from(KnowledgeDocument).where(
        KnowledgeDocument.chatbot_id == chatbot_id, KnowledgeDocument.organization_id == ctx.organization_id
    ))
    if count >= settings.MAX_DOCUMENTS_PER_CHATBOT:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"This chatbot already has the maximum of {settings.MAX_DOCUMENTS_PER_CHATBOT} documents")


def _create_document(db: Session, ctx: TenantContext, bot: Chatbot, *, title: str, filename: str,
                     file_type: str, ext: str, data: bytes, request: Request,
                     background: BackgroundTasks) -> KnowledgeDocument:
    checksum = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(KnowledgeDocument.title).where(
        KnowledgeDocument.chatbot_id == bot.id, KnowledgeDocument.checksum_sha256 == checksum
    ))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, f'This content is already uploaded to this chatbot as "{existing}"')

    doc_id = new_id()
    path = storage.save_document(ctx.organization_id, bot.id, doc_id, ext, data)
    doc = KnowledgeDocument(
        id=doc_id,
        organization_id=ctx.organization_id,  # always from the trusted context
        chatbot_id=bot.id,
        uploaded_by=ctx.user.id,
        title=title[:255],
        original_filename=filename[:255],
        file_type=file_type,
        file_size=len(data),
        storage_path=path,
        checksum_sha256=checksum,
        status=DocumentStatus.PENDING,
    )
    db.add(doc)
    log_event(db, "knowledge.uploaded", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="knowledge_document", target_id=doc_id,
              details={"chatbot_id": bot.id, "filename": filename, "size": len(data)}, request=request)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        storage.delete_document(path)
        raise HTTPException(status.HTTP_409_CONFLICT, "This content is already uploaded to this chatbot")
    background.add_task(process_document, doc_id)
    return doc


# ---------- endpoints ----------

@router.get("/config", response_model=KnowledgeConfig)
def knowledge_config(_: TenantContext = Depends(get_tenant)):
    return KnowledgeConfig(
        embeddings_configured=settings.embeddings_configured,
        embedding_model=settings.EMBEDDING_MODEL,
        max_upload_mb=settings.MAX_UPLOAD_MB,
        max_documents_per_chatbot=settings.MAX_DOCUMENTS_PER_CHATBOT,
        allowed_extensions=sorted(ALLOWED_EXTENSIONS),
    )


@router.post("/upload", response_model=KnowledgeDocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    request: Request,
    background: BackgroundTasks,
    chatbot_id: str = Form(...),
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    ctx: TenantContext = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    bot = _get_org_chatbot(db, ctx, chatbot_id)
    _check_document_limit(db, ctx, bot.id)

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {settings.MAX_UPLOAD_MB} MB")

    filename = (file.filename or "document").replace("\\", "/").split("/")[-1]
    try:
        file_type, ext = detect_file_type(filename, data)
    except ProcessingError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))

    clean_title = (title or "").strip() or filename.rsplit(".", 1)[0]
    return _create_document(db, ctx, bot, title=clean_title, filename=filename, file_type=file_type, ext=ext,
                            data=data, request=request, background=background)


@router.post("/text", response_model=KnowledgeDocumentOut, status_code=status.HTTP_201_CREATED)
def add_text_knowledge(body: TextKnowledgeCreate, request: Request, background: BackgroundTasks,
                       ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    """Paste text directly (FAQs, policies) without creating a file."""
    bot = _get_org_chatbot(db, ctx, body.chatbot_id)
    _check_document_limit(db, ctx, bot.id)
    title = body.title.strip()
    data = body.content.encode("utf-8")
    return _create_document(db, ctx, bot, title=title, filename=f"{title}.txt", file_type="text", ext="txt",
                            data=data, request=request, background=background)


@router.get("", response_model=list[KnowledgeDocumentOut])
def list_documents(chatbot_id: str | None = Query(default=None),
                   ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    stmt = select(KnowledgeDocument).where(KnowledgeDocument.organization_id == ctx.organization_id)
    if chatbot_id:
        stmt = stmt.where(KnowledgeDocument.chatbot_id == chatbot_id)
    return db.scalars(stmt.order_by(KnowledgeDocument.created_at.desc())).all()


@router.get("/{document_id}", response_model=KnowledgeDocumentOut)
def get_document(document_id: str, ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    return _get_org_document(db, ctx, document_id)


@router.get("/{document_id}/chunks", response_model=ChunkPage)
def list_chunks(document_id: str, offset: int = Query(default=0, ge=0), limit: int = Query(default=20, ge=1, le=100),
                ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    doc = _get_org_document(db, ctx, document_id)
    base = select(DocumentChunk).where(
        DocumentChunk.document_id == doc.id, DocumentChunk.organization_id == ctx.organization_id
    )
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    items = db.scalars(base.order_by(DocumentChunk.chunk_index).offset(offset).limit(limit)).all()
    return ChunkPage(total=total, items=items)


@router.post("/{document_id}/reprocess", response_model=KnowledgeDocumentOut)
def reprocess_document(document_id: str, request: Request, background: BackgroundTasks,
                       ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    doc = _get_org_document(db, ctx, document_id)
    if doc.status in DocumentStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "This document is already being processed")
    doc.status = DocumentStatus.PENDING
    doc.error_message = None
    log_event(db, "knowledge.reprocessed", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="knowledge_document", target_id=doc.id, request=request)
    db.commit()
    background.add_task(process_document, doc.id)
    return doc


@router.delete("/{document_id}", response_model=MessageResponse)
def delete_document(document_id: str, request: Request,
                    ctx: TenantContext = Depends(require_org_admin), db: Session = Depends(get_db)):
    doc = _get_org_document(db, ctx, document_id)
    try:
        vector_store.delete(ctx.organization_id, doc.chatbot_id, doc.id)
    except Exception:
        logger.exception("Could not delete vectors for document %s", doc.id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Vector database unavailable. Please try again.")
    storage.delete_document(doc.storage_path)
    log_event(db, "knowledge.deleted", organization_id=ctx.organization_id, user_id=ctx.user.id,
              target_type="knowledge_document", target_id=doc.id,
              details={"title": doc.title, "chatbot_id": doc.chatbot_id}, request=request)
    db.delete(doc)  # chunks cascade in PostgreSQL
    db.commit()
    return MessageResponse(message="Document deleted")


@router.post("/search", response_model=list[KnowledgeSearchResult])
def search_knowledge(body: KnowledgeSearchRequest,
                     ctx: TenantContext = Depends(get_tenant), db: Session = Depends(get_db)):
    """Test retrieval: shows which chunks the chatbot would use to answer a question."""
    bot = _get_org_chatbot(db, ctx, body.chatbot_id)
    try:
        results = retrieve(db, ctx.organization_id, bot.id, body.query, top_k=body.top_k, min_score=0.0)
    except ProcessingError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc))
    except Exception:
        logger.exception("Knowledge search failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Search is temporarily unavailable.")
    return [KnowledgeSearchResult(**r.__dict__) for r in results]
