"""Durable, bounded document steps for a request-driven free web service."""

from sqlalchemy.exc import OperationalError

from src.core.exceptions import (
    ConflictException,
    NotFoundException,
    ServiceUnavailableException,
    SupportDeskException,
    ValidationException,
)
from src.models import Document, DocumentChunk, DocumentStatus, KnowledgeSourceType, KnowledgeVector
from src.services.document_chunker import document_chunker
from src.services.document_parser import document_parser
from src.services.embeddings import embedding_service, validate_embedding
from src.services.storage import document_storage_provider


def process_document_step(db, document_id, organization_id):
    try:
        doc = (
            db.query(Document)
            .filter(
                Document.id == document_id,
                Document.organization_id == organization_id,
                Document.deleted_at.is_(None),
            )
            .with_for_update(nowait=True)
            .first()
        )
    except OperationalError as exc:
        db.rollback()
        if getattr(exc.orig, "pgcode", None) == "55P03":
            raise ConflictException(
                "This document is already being processed. Refresh and retry."
            ) from None
        raise ServiceUnavailableException("Document processing database is unavailable") from None
    if not doc:
        raise NotFoundException("Document not found")
    if doc.status == DocumentStatus.COMPLETED:
        db.commit()
        return doc
    if doc.status == DocumentStatus.ARCHIVED:
        raise ValidationException("Archived documents cannot be processed")

    try:
        # A savepoint lets us retain the outer row lock even if a step fails.
        with db.begin_nested():
            doc.status = DocumentStatus.PROCESSING
            chunks = (
                db.query(DocumentChunk)
                .filter_by(document_id=doc.id)
                .order_by(DocumentChunk.chunk_index)
                .all()
            )
            if not chunks:
                if doc.file_size > 5 * 1024 * 1024:
                    raise ValidationException("Request processing supports documents up to 5 MB")
                with document_storage_provider.materialize(doc.file_url) as path:
                    if doc.mime_type == "application/pdf":
                        import pypdf

                        with open(path, "rb") as source:
                            if len(pypdf.PdfReader(source).pages) > 100:
                                raise ValidationException(
                                    "Request processing supports at most 100 PDF pages"
                                )
                    if (
                        doc.mime_type
                        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    ):
                        from zipfile import ZipFile

                        with ZipFile(path) as archive:
                            if (
                                sum(entry.file_size for entry in archive.infolist())
                                > 20 * 1024 * 1024
                            ):
                                raise ValidationException(
                                    "DOCX contents exceed the processing size limit"
                                )
                    content, metadata = document_parser.extract(path, doc.mime_type)
                if not content.strip() or len(content) > 100000:
                    raise ValidationException(
                        "Document must contain 1–100,000 extractable characters"
                    )
                parsed = document_chunker.chunk(content, str(doc.id))
                if not parsed or len(parsed) > 64 or any(len(c["content"]) > 8000 for c in parsed):
                    raise ValidationException(
                        "Document exceeds the request processing chunk limits"
                    )
                chunks = [
                    DocumentChunk(
                        document_id=doc.id,
                        **{
                            key: c[key]
                            for key in (
                                "chunk_index",
                                "content",
                                "page_number",
                                "character_count",
                                "word_count",
                                "content_hash",
                            )
                        },
                    )
                    for c in parsed
                ]
                db.add_all(chunks)
                db.flush()
                doc.metadata_json = {**(doc.metadata_json or {}), **metadata}
                doc.page_count = metadata.get("page_count")

            indexed = {
                row[0]
                for row in db.query(KnowledgeVector.chunk_id)
                .filter(
                    KnowledgeVector.document_id == doc.id,
                    KnowledgeVector.organization_id == organization_id,
                )
                .all()
            }
            pending = [chunk for chunk in chunks if chunk.id not in indexed]
            batch = pending[:2]
            if batch:
                embeddings = embedding_service.get_embeddings([chunk.content for chunk in batch])
                if len(embeddings) != len(batch):
                    raise ServiceUnavailableException("Embedding response was incomplete")
                for chunk, embedding in zip(batch, embeddings, strict=True):
                    db.add(
                        KnowledgeVector(
                            organization_id=organization_id,
                            document_id=doc.id,
                            chunk_id=chunk.id,
                            source_type=KnowledgeSourceType.DOCUMENT,
                            embedding=validate_embedding(embedding),
                            title=f"{doc.title} - Part {chunk.chunk_index + 1}",
                            content=chunk.content,
                            metadata_json={"page_number": chunk.page_number},
                        )
                    )
            done = len(chunks) - len(pending) + len(batch)
            doc.status = DocumentStatus.COMPLETED if done == len(chunks) else DocumentStatus.QUEUED
            doc.error_message = None
            doc.metadata_json = {
                **(doc.metadata_json or {}),
                "total_chunks": len(chunks),
                "indexed_chunks": done,
                "processing_mode": "request",
            }
        db.commit()
        db.refresh(doc)
        return doc
    except Exception as exc:
        doc.status = DocumentStatus.FAILED
        doc.error_message = "Processing did not complete. Saved progress can be resumed."
        db.commit()
        if isinstance(exc, SupportDeskException):
            raise
        raise ServiceUnavailableException(
            "Document processing failed; saved progress can be resumed"
        ) from None
