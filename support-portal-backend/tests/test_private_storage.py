import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from src.core.exceptions import NotFoundException, ServiceUnavailableException
from src.services.storage import LocalStorageProvider, SupabaseDocumentStorageProvider


def provider():
    return SupabaseDocumentStorageProvider(
        "https://synthetic.supabase.co", "synthetic-secret", "supportdesk-documents"
    )


def test_remote_objects_are_private_and_content_roundtrips():
    storage = provider()

    def reply(method, url, **kwargs):
        if "/bucket/" in url:
            return httpx.Response(200, json={"public": False})
        return httpx.Response(200, content=b"private")

    with patch("src.services.storage.httpx.request", side_effect=reply) as request:
        reference = storage.upload_file(b"private", "../../report.txt", "text/plain")
        assert reference.startswith("supabase://supportdesk-documents/")
        assert storage.read_file(reference) == b"private"
        kwargs = request.call_args.kwargs
        assert kwargs["headers"] == {"apikey": "synthetic-secret"}
        assert kwargs["follow_redirects"] is False
        assert "/object/authenticated/" in request.call_args.args[1]
        with storage.materialize(reference) as path:
            assert Path(path).read_bytes() == b"private"
        assert not Path(path).exists()


def test_public_bucket_rejected_before_upload():
    with patch(
        "src.services.storage.httpx.request",
        return_value=httpx.Response(200, json={"public": True}),
    ) as request:
        with pytest.raises(ServiceUnavailableException):
            provider().upload_file(b"private", "file.txt", "text/plain")
        assert request.call_count == 1
        assert request.call_args.args[0] == "GET"


@pytest.mark.parametrize(
    "reference",
    [
        "supabase://other/file.txt",
        "https://attacker.example/private",
        "supabase://supportdesk-documents/../private.txt",
        "supabase://supportdesk-documents/not-a-uuid.txt",
    ],
)
def test_remote_reference_cannot_escape_bucket(reference):
    with patch("src.services.storage.httpx.request") as request:
        with pytest.raises(NotFoundException):
            provider().read_file(reference)
        request.assert_not_called()


@pytest.mark.parametrize("status", [301, 401, 403, 500])
def test_storage_failure_is_explicit_and_does_not_leak_secrets(status):
    with patch(
        "src.services.storage.httpx.request",
        return_value=httpx.Response(status, text="synthetic-secret"),
    ):
        with pytest.raises(ServiceUnavailableException) as caught:
            provider().read_file(f"supabase://supportdesk-documents/{uuid.uuid4()}.txt")
        assert "synthetic-secret" not in str(caught.value)


def test_legacy_local_read_rejects_traversal_and_cleans_temp_on_failure(tmp_path):
    storage = LocalStorageProvider(str(tmp_path), "/static/uploads/documents")
    reference = storage.upload_file(b"private", "file.txt", "text/plain")
    with pytest.raises(RuntimeError):
        with storage.materialize(reference) as path:
            raise RuntimeError("parser failure")
    assert not Path(path).exists()
    with pytest.raises(NotFoundException):
        storage.read_file("/static/uploads/documents/../outside.txt")


def test_document_retry_replaces_chunks_and_completed_delivery_is_noop(db_session, tmp_path):
    from src.models import Document, DocumentChunk, DocumentStatus, KnowledgeVector
    from src.workers.document_tasks import process_document_task
    from tests.test_ticket_copilot import _setup_org_and_agent

    org, actor = _setup_org_and_agent(db_session, "Storage", "storage-worker@example.com")
    storage = LocalStorageProvider(str(tmp_path), "/private-documents")
    reference = storage.upload_file(
        b"Synthetic password reset instructions.", "help.txt", "text/plain"
    )
    doc = Document(
        organization_id=org.id,
        uploader_id=actor.id,
        title="Synthetic",
        original_filename="help.txt",
        file_url=reference,
        mime_type="text/plain",
        file_size=38,
        status=DocumentStatus.QUEUED,
    )
    db_session.add(doc)
    db_session.commit()
    with (
        patch("src.workers.document_tasks.SessionLocal", return_value=db_session),
        patch.object(db_session, "close"),
        patch("src.services.storage.document_storage_provider", storage),
        patch(
            "src.workers.document_tasks.embedding_service.get_embedding", return_value=[0.1] * 768
        ) as embed,
    ):
        process_document_task.run(str(doc.id))
        assert doc.status == DocumentStatus.COMPLETED
        assert db_session.query(DocumentChunk).filter_by(document_id=doc.id).count() == 1
        process_document_task.run(str(doc.id))
        assert embed.call_count == 1
        doc.status = DocumentStatus.FAILED
        db_session.commit()
        process_document_task.run(str(doc.id))
        assert embed.call_count == 2
        assert db_session.query(DocumentChunk).filter_by(document_id=doc.id).count() == 1
        assert db_session.query(KnowledgeVector).filter_by(document_id=doc.id).count() == 1
