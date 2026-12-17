"""Local file storage for uploaded documents.

Paths are built ONLY from server-generated UUIDs (never from user file names),
so a malicious file name cannot escape the upload folder.
Swap this module for S3 / GCS storage in production.
"""

import shutil
from pathlib import Path

from app.core.config import settings


def _root() -> Path:
    root = Path(settings.UPLOAD_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe(path: Path) -> Path:
    resolved = path.resolve()
    if _root() not in resolved.parents and resolved != _root():
        raise ValueError("Invalid storage path")
    return resolved


def save_document(organization_id: str, chatbot_id: str, document_id: str, ext: str, data: bytes) -> str:
    rel = Path(organization_id) / chatbot_id / f"{document_id}.{ext}"
    path = _safe(_root() / rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return rel.as_posix()


def read_document(storage_path: str) -> bytes:
    return _safe(_root() / storage_path).read_bytes()


def delete_document(storage_path: str) -> None:
    path = _safe(_root() / storage_path)
    path.unlink(missing_ok=True)


def delete_chatbot_files(organization_id: str, chatbot_id: str) -> None:
    path = _safe(_root() / organization_id / chatbot_id)
    shutil.rmtree(path, ignore_errors=True)
