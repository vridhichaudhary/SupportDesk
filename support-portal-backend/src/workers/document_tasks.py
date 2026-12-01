import time
import uuid

import structlog

from src.core.celery_app import celery_app
from src.core.database import SessionLocal
from src.models import Document, DocumentChunk, DocumentStatus, KnowledgeSourceType, KnowledgeVector
from src.services.document_chunker import document_chunker
from src.services.document_parser import document_parser
from src.services.embeddings import embedding_service

logger = structlog.get_logger()


@celery_app.task(bind=True, max_retries=3)
def process_document_task(self, document_id_str: str):
    """
    Background job to parse a document and extract chunks.
    """
    logger.info("Starting document processing", document_id=document_id_str)

    db = SessionLocal()
    try:
        document_id = uuid.UUID(document_id_str)
        doc = (
            db.query(Document)
            .filter(Document.id == document_id, Document.deleted_at.is_(None))
            .with_for_update(skip_locked=True)
            .first()
        )

        if not doc:
            logger.error("Document not found for processing", document_id=document_id_str)
            return

        if doc.status in (DocumentStatus.COMPLETED, DocumentStatus.PROCESSING):
            return

        # Update status to processing
        doc.status = DocumentStatus.PROCESSING  # type: ignore[assignment]
        db.commit()

        start_time = time.time()

        from src.services.storage import document_storage_provider

        with document_storage_provider.materialize(doc.file_url) as file_path:
            extracted_text, metadata = document_parser.extract(file_path, doc.mime_type)

        # Merge metadata
        if metadata:
            current_meta = dict(doc.metadata_json)
            current_meta.update(metadata)
            doc.metadata_json = current_meta  # type: ignore[assignment]

            if "page_count" in metadata:
                doc.page_count = metadata["page_count"]

        # 2. Chunk text
        chunks_data = document_chunker.chunk(extracted_text, document_id_str)

        # 3. Save chunks and generate embeddings
        db.query(KnowledgeVector).filter(KnowledgeVector.document_id == document_id).delete(
            synchronize_session=False
        )
        db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).delete(
            synchronize_session=False
        )
        for c in chunks_data:
            chunk = DocumentChunk(
                document_id=document_id,
                chunk_index=c["chunk_index"],
                content=c["content"],
                page_number=c["page_number"],
                character_count=c["character_count"],
                word_count=c["word_count"],
                content_hash=c["content_hash"],
            )
            db.add(chunk)
            db.flush()  # flush to get chunk.id

            # Generate embedding
            embedding = embedding_service.get_embedding(
                c["content"], task_type="retrieval_document"
            )
            if embedding:
                vector_entry = KnowledgeVector(
                    organization_id=doc.organization_id,
                    embedding=embedding,
                    source_type=KnowledgeSourceType.DOCUMENT,
                    document_id=document_id,
                    chunk_id=chunk.id,
                    title=f"{doc.title} - Part {c['chunk_index'] + 1}",
                    content=c["content"],
                    metadata_json={
                        "page_number": c["page_number"],
                        "original_filename": doc.original_filename,
                    },
                )
                db.add(vector_entry)

        # Update document completion
        end_time = time.time()
        current_meta = dict(doc.metadata_json)
        current_meta["processing_time_seconds"] = round(end_time - start_time, 2)
        current_meta["total_chunks"] = len(chunks_data)
        doc.metadata_json = current_meta  # type: ignore[assignment]

        doc.status = DocumentStatus.COMPLETED  # type: ignore[assignment]
        db.commit()

        logger.info(
            "Document processing completed", document_id=document_id_str, chunks=len(chunks_data)
        )

    except Exception as e:
        logger.error(
            "Document processing failed", error_type=type(e).__name__, document_id=document_id_str
        )
        db.rollback()
        # Mark as failed in DB
        try:
            doc = db.query(Document).filter(Document.id == uuid.UUID(document_id_str)).first()
            if doc:
                doc.status = DocumentStatus.FAILED  # type: ignore[assignment]
                doc.error_message = "Document processing failed. Please retry or contact support."  # type: ignore[assignment]
                db.commit()
        except Exception as inner_e:
            logger.error(
                "Failed to update document error status", error_type=type(inner_e).__name__
            )

        raise self.retry(exc=e, countdown=60) from e
    finally:
        db.close()
