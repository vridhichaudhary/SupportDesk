from unittest.mock import patch

import pytest

from src.core.exceptions import NotFoundException, ServiceUnavailableException
from src.models import Document, DocumentChunk, DocumentStatus, KnowledgeVector
from src.services.document_processing import process_document_step
from src.services.storage import LocalStorageProvider
from tests.test_ticket_copilot import _setup_org_and_agent


def setup_document(db, tmp_path):
    org, actor = _setup_org_and_agent(db, "Steps", "document-steps@example.com")
    storage = LocalStorageProvider(str(tmp_path), "/private-steps")
    content = ("A" * 1400 + "\n\n" + "B" * 1400 + "\n\n" + "C" * 1400).encode()
    doc = Document(
        organization_id=org.id,
        uploader_id=actor.id,
        title="Steps",
        original_filename="steps.txt",
        mime_type="text/plain",
        file_size=len(content),
        file_url=storage.upload_file(content, "steps.txt", "text/plain"),
        status=DocumentStatus.QUEUED,
    )
    db.add(doc)
    db.commit()
    return org, doc, storage


def test_document_steps_resume_without_reembedding_completed_chunks(db_session, tmp_path):
    org, doc, storage = setup_document(db_session, tmp_path)
    with (
        patch("src.services.document_processing.document_storage_provider", storage),
        patch(
            "src.services.document_processing.embedding_service.get_embeddings",
            side_effect=lambda texts: [[0.1] * 768 for _ in texts],
        ) as embed,
    ):
        process_document_step(db_session, doc.id, org.id)
        assert doc.status == DocumentStatus.QUEUED
        assert doc.metadata_json["indexed_chunks"] == 2
        old_ids = {row.id for row in db_session.query(KnowledgeVector).all()}
        embed.side_effect = ServiceUnavailableException("Synthetic provider outage")
        with pytest.raises(ServiceUnavailableException):
            process_document_step(db_session, doc.id, org.id)
        assert doc.status == DocumentStatus.FAILED
        assert {row.id for row in db_session.query(KnowledgeVector).all()} == old_ids
        embed.side_effect = lambda texts: [[0.1] * 768 for _ in texts]
        process_document_step(db_session, doc.id, org.id)
        assert doc.status == DocumentStatus.COMPLETED
        assert (
            db_session.query(KnowledgeVector).count()
            == db_session.query(DocumentChunk).count()
            == 3
        )
        calls = embed.call_count
        process_document_step(db_session, doc.id, org.id)
        assert embed.call_count == calls


def test_cross_tenant_processing_never_reads_file(db_session, tmp_path):
    _, doc, storage = setup_document(db_session, tmp_path)
    foreign, _ = _setup_org_and_agent(db_session, "Foreign", "foreign-step@example.com")
    with (
        patch("src.services.document_processing.document_storage_provider", storage),
        patch.object(storage, "materialize") as read,
    ):
        with pytest.raises(NotFoundException):
            process_document_step(db_session, doc.id, foreign.id)
        read.assert_not_called()


def test_chunking_preserves_boundary_paragraphs_and_splits_long_inputs():
    from src.services.document_chunker import document_chunker

    content = "A" * 1400 + "\n\n" + "B" * 3200 + "\n\n" + "C" * 1400
    chunks = document_chunker.chunk(content, "synthetic")
    combined = "".join(chunk["content"].replace("\n", "") for chunk in chunks)
    assert combined == content.replace("\n", "")
    assert all(len(chunk["content"]) <= 1500 for chunk in chunks)


def test_request_upload_and_process_api_never_dispatches_celery(
    client, db_session, tmp_path, monkeypatch
):
    from src.core.config import settings
    from src.core.dependencies import get_current_user
    from src.main import app
    from src.models import UserRole

    monkeypatch.setattr(settings, "DOCUMENT_PROCESSING_MODE", "request")
    _, actor = _setup_org_and_agent(db_session, "API steps", "api-steps@example.com")
    app.dependency_overrides[get_current_user] = lambda: actor
    storage = LocalStorageProvider(str(tmp_path), "/private-api-documents")
    with (
        patch("src.api.v1.documents.document_storage_provider", storage),
        patch("src.services.document_processing.document_storage_provider", storage),
        patch("src.api.v1.documents.process_document_task.delay") as dispatch,
        patch(
            "src.services.document_processing.embedding_service.get_embeddings",
            side_effect=lambda texts: [[0.1] * 768 for _ in texts],
        ),
    ):
        upload = client.post(
            "/api/v1/documents/upload",
            files={
                "file": ("synthetic.txt", b"Synthetic password reset instructions.", "text/plain")
            },
        )
        assert upload.status_code == 202
        assert upload.json()["metadata_json"]["processing_mode"] == "request"
        dispatch.assert_not_called()
        path = "/api/v1/documents/" + upload.json()["id"] + "/process"
        result = client.post(path)
        assert result.status_code == 200
        assert result.json()["status"] == "COMPLETED"
        assert client.post(path).json()["metadata_json"]["indexed_chunks"] == 1
        actor.role = UserRole.CUSTOMER
        db_session.commit()
        assert client.post(path).status_code == 403
