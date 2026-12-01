import uuid
from typing import Optional

import redis
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import desc
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.dependencies import get_current_user, get_db, get_redis
from src.core.permissions import permission_engine
from src.models import Document, DocumentChunk, DocumentStatus, User, UserRole
from src.schemas.document import DocumentChunkListResponse, DocumentListResponse, DocumentResponse
from src.services.storage import document_storage_provider
from src.workers.document_tasks import process_document_task


def require_staff_documents(current_user: User = Depends(get_current_user)):
    # Uploaded documents have no customer publication/visibility contract.
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN, UserRole.AGENT):
        raise HTTPException(status_code=403, detail="Documents are restricted to support staff")
    return current_user


router = APIRouter(
    prefix="/documents", tags=["documents"], dependencies=[Depends(require_staff_documents)]
)


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a document for processing",
)
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    """
    Uploads a file, saves it to storage, creates a Document record,
    and enqueues a background task for processing.
    """
    if not permission_engine.has_permission(
        db,
        redis_client,
        current_user.id,
        current_user.role,
        current_user.organization_id,
        "upload_documents",
    ):
        raise HTTPException(status_code=403, detail="Not authorized to upload documents")

    # Validate file extension
    allowed_types = [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/plain",
        "text/markdown",
    ]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: PDF, DOCX, TXT, MD. Got: {file.content_type}",
        )

    # Read file size (up to ~50MB limit)
    file_bytes = file.file.read(50 * 1024 * 1024 + 1)
    file_size = len(file_bytes)
    if file_size > 50 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 50MB)")
    if settings.DOCUMENT_PROCESSING_MODE == "request" and file_size > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Request processing supports files up to 5MB")

    # Save file using storage provider
    file_url = document_storage_provider.upload_file(
        file_bytes, file.filename or "unknown.pdf", file.content_type
    )

    # Create DB record
    doc = Document(
        organization_id=current_user.organization_id,
        uploader_id=current_user.id,
        title=file.filename or "Untitled Document",
        original_filename=file.filename or "unknown.pdf",
        file_url=file_url,
        mime_type=file.content_type,
        file_size=file_size,
        status=DocumentStatus.QUEUED,
        metadata_json={"processing_mode": settings.DOCUMENT_PROCESSING_MODE},
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Enqueue celery task
    if settings.DOCUMENT_PROCESSING_MODE == "celery":
        process_document_task.delay(str(doc.id))

    return doc


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List organization documents",
)
def list_documents(
    skip: int = 0,
    limit: int = 50,
    status: Optional[DocumentStatus] = None,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    """
    List all documents in the organization, with optional status filter.
    """
    if not permission_engine.has_permission(
        db,
        redis_client,
        current_user.id,
        current_user.role,
        current_user.organization_id,
        "view_documents",
    ):
        raise HTTPException(status_code=403, detail="Not authorized to view documents")

    query = db.query(Document).filter(
        Document.organization_id == current_user.organization_id, Document.deleted_at.is_(None)
    )

    if status:
        query = query.filter(Document.status == status)

    total = query.count()
    items = query.order_by(desc(Document.created_at)).offset(skip).limit(limit).all()

    return {"items": items, "total": total}


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get document details",
)
def get_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    """
    Get document metadata by ID.
    """
    if not permission_engine.has_permission(
        db,
        redis_client,
        current_user.id,
        current_user.role,
        current_user.organization_id,
        "view_documents",
    ):
        raise HTTPException(status_code=403, detail="Not authorized")

    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
            Document.deleted_at.is_(None),
        )
        .first()
    )

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    return doc


@router.get(
    "/{document_id}/chunks",
    response_model=DocumentChunkListResponse,
    summary="List chunks for a document",
)
def get_document_chunks(
    document_id: uuid.UUID,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve the extracted text chunks for a processed document.
    """
    if not permission_engine.has_permission(
        db,
        redis_client,
        current_user.id,
        current_user.role,
        current_user.organization_id,
        "view_documents",
    ):
        raise HTTPException(status_code=403, detail="Not authorized")

    # Verify doc belongs to org
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
            Document.deleted_at.is_(None),
        )
        .first()
    )

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    query = db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id)
    total = query.count()
    items = query.order_by(DocumentChunk.chunk_index).offset(skip).limit(limit).all()

    return {"items": items, "total": total}


@router.post(
    "/{document_id}/retry",
    response_model=DocumentResponse,
    summary="Retry processing a failed document",
)
def retry_document_processing(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    if not permission_engine.has_permission(
        db,
        redis_client,
        current_user.id,
        current_user.role,
        current_user.organization_id,
        "upload_documents",
    ):
        raise HTTPException(status_code=403, detail="Not authorized to manage documents")

    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
            Document.deleted_at.is_(None),
        )
        .first()
    )

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.status not in (DocumentStatus.FAILED, DocumentStatus.UPLOADED):
        raise HTTPException(status_code=400, detail="Can only retry failed or pending uploads")

    # Clear existing chunks
    if settings.DOCUMENT_PROCESSING_MODE == "celery":
        db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).delete()

    doc.status = DocumentStatus.QUEUED  # type: ignore[assignment]
    doc.error_message = None  # type: ignore[assignment]
    db.commit()
    db.refresh(doc)

    if settings.DOCUMENT_PROCESSING_MODE == "celery":
        process_document_task.delay(str(doc.id))

    return doc


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document",
)
def delete_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    """
    Soft-delete a document and remove its file from storage.
    Note: Chunk and embedding cleanup will be handled by background workers.
    """
    if not permission_engine.has_permission(
        db,
        redis_client,
        current_user.id,
        current_user.role,
        current_user.organization_id,
        "delete_documents",
    ):
        raise HTTPException(status_code=403, detail="Not authorized to manage documents")

    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
            Document.deleted_at.is_(None),
        )
        .first()
    )

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Delete file from storage
    document_storage_provider.delete_file(doc.file_url)  # type: ignore[arg-type]

    # Delete DB record (cascade will handle chunks)
    db.delete(doc)
    db.commit()
    return None


@router.get("/{document_id}/download", summary="Download an authorized document")
def download_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    doc = get_document(document_id, db, redis_client, current_user)
    content = document_storage_provider.read_file(doc.file_url)
    from urllib.parse import quote

    return Response(
        content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(doc.original_filename, safe=""),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{document_id}/process", response_model=DocumentResponse)
def process_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    if settings.DOCUMENT_PROCESSING_MODE != "request":
        raise HTTPException(
            status_code=409, detail="Documents are processed by the configured worker"
        )
    if not permission_engine.has_permission(
        db,
        redis_client,
        current_user.id,
        current_user.role,
        current_user.organization_id,
        "upload_documents",
    ):
        raise HTTPException(status_code=403, detail="Not authorized to process documents")
    from src.services.document_processing import process_document_step

    return process_document_step(db, document_id, current_user.organization_id)
