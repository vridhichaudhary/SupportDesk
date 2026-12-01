"""Regression coverage for real authorization/configuration failure boundaries."""

import asyncio
from unittest.mock import MagicMock, patch

import pytest

from src.core.config import settings
from src.core.dependencies import get_current_user
from src.core.exceptions import NotFoundException, ServiceUnavailableException
from src.main import app
from src.models import (
    AISuggestion,
    AuditLog,
    Document,
    DocumentStatus,
    KBArticle,
    KBArticleStatus,
    KnowledgeSourceType,
    KnowledgeVector,
    SuggestionStatus,
    User,
    UserRole,
    VisibilityLevel,
)
from src.services.embeddings import GeminiEmbeddingProvider, UnconfiguredEmbeddingProvider
from src.services.oauth import GitHubOAuthProvider, GoogleOAuthProvider
from src.services.retrieval import retrieval_service
from src.services.ticket_copilot import ticket_copilot_service
from tests.test_ticket_copilot import _setup_org_and_agent, _setup_ticket


@pytest.mark.parametrize(
    "provider,prefix", [(GoogleOAuthProvider, "GOOGLE"), (GitHubOAuthProvider, "GITHUB")]
)
@pytest.mark.parametrize("environment", ["production", "development", "testing"])
@pytest.mark.parametrize("missing", ["id", "secret", "both", "legacy_mock"])
def test_unconfigured_oauth_never_returns_an_identity(
    monkeypatch, provider, prefix, environment, missing
):
    monkeypatch.setattr(settings, "ENVIRONMENT", environment)
    monkeypatch.setenv(f"{prefix}_CLIENT_ID", "configured-id")
    monkeypatch.setenv(f"{prefix}_CLIENT_SECRET", "configured-secret")
    if missing in ("id", "both"):
        monkeypatch.delenv(f"{prefix}_CLIENT_ID")
    if missing in ("secret", "both"):
        monkeypatch.delenv(f"{prefix}_CLIENT_SECRET")
    if missing == "legacy_mock":
        monkeypatch.setenv(f"{prefix}_CLIENT_ID", f"mock-{prefix.lower()}-client-id")
    instance = provider()
    with patch("src.services.oauth.httpx.AsyncClient") as transport:
        with pytest.raises(ServiceUnavailableException):
            instance.get_authorization_url("state")
        with pytest.raises(ServiceUnavailableException):
            asyncio.run(instance.get_user_info("untrusted-code"))
        transport.assert_not_called()


@pytest.mark.parametrize("action", ["accept", "edit", "reject"])
def test_cross_tenant_suggestion_action_is_rejected(client, db_session, action):
    org, agent = _setup_org_and_agent(db_session, "Victim", "victim@bounds.test")
    _, attacker = _setup_org_and_agent(db_session, "Other", "attacker@bounds.test")
    ticket = _setup_ticket(db_session, org, agent)
    suggestion = AISuggestion(
        ticket_id=ticket.id, suggested_reply="Original", status=SuggestionStatus.PENDING
    )
    db_session.add(suggestion)
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: attacker
    response = client.post(
        f"/api/v1/tickets/{ticket.id}/copilot-draft/{suggestion.id}/action",
        json={"action": action, "edited_reply": "Attacker edit"},
    )
    assert response.status_code == 404
    db_session.refresh(suggestion)
    assert suggestion.status == SuggestionStatus.PENDING
    assert suggestion.suggested_reply == "Original"
    assert db_session.query(AuditLog).filter(AuditLog.entity_id == suggestion.id).count() == 0


def test_deleted_ticket_suggestion_cannot_be_reviewed(db_session):
    from datetime import datetime, timezone

    org, agent = _setup_org_and_agent(db_session)
    ticket = _setup_ticket(db_session, org, agent)
    ticket.deleted_at = datetime.now(timezone.utc)
    suggestion = AISuggestion(ticket_id=ticket.id, suggested_reply="Original")
    db_session.add(suggestion)
    db_session.commit()
    with pytest.raises(NotFoundException):
        ticket_copilot_service.record_draft_action(
            db_session, ticket.id, suggestion.id, "accept", agent
        )


@pytest.fixture
def knowledge_fixture(db_session):
    org, agent = _setup_org_and_agent(db_session)
    customer = User(
        organization_id=org.id,
        email="customer@bounds.test",
        password_hash="unused",
        first_name="Customer",
        last_name="Test",
        role=UserRole.CUSTOMER,
        is_active=True,
    )
    db_session.add(customer)
    db_session.flush()
    articles = {}
    for visibility in VisibilityLevel:
        for status in (KBArticleStatus.PUBLISHED, KBArticleStatus.DRAFT):
            key = f"{visibility.value}-{status.value}"
            article = KBArticle(
                organization_id=org.id,
                author_id=agent.id,
                title=key,
                slug=key.lower(),
                content=f"Content {key}",
                status=status,
                visibility=visibility,
            )
            db_session.add(article)
            db_session.flush()
            db_session.add(
                KnowledgeVector(
                    organization_id=org.id,
                    knowledge_article_id=article.id,
                    source_type=KnowledgeSourceType.KB_ARTICLE,
                    embedding=[0.1] * 768,
                    title=key,
                    content=article.content,
                )
            )
            articles[key] = article
    doc = Document(
        organization_id=org.id,
        title="Internal document",
        original_filename="private.txt",
        mime_type="text/plain",
        file_size=10,
        file_url="/static/uploads/documents/private.txt",
        status=DocumentStatus.COMPLETED,
    )
    db_session.add(doc)
    db_session.flush()
    db_session.add(
        KnowledgeVector(
            organization_id=org.id,
            document_id=doc.id,
            source_type=KnowledgeSourceType.DOCUMENT,
            embedding=[0.1] * 768,
            title=doc.title,
            content="Internal document secret",
        )
    )
    db_session.commit()
    return org, agent, customer, articles


def test_customer_retrieval_only_returns_published_public_knowledge(db_session, knowledge_fixture):
    org, _, customer, _ = knowledge_fixture
    with patch("src.services.retrieval.embedding_service.get_embedding", return_value=[0.1] * 768):
        result = retrieval_service.search(db_session, org.id, "help", top_k=100, actor=customer)
        public_default = retrieval_service.search(db_session, org.id, "help", top_k=100)
    assert [row["title"] for row in result] == ["PUBLIC-PUBLISHED"]
    assert public_default == result


def test_retrieval_respects_revoked_read_permissions(db_session, knowledge_fixture):
    org, agent, _, _ = knowledge_fixture
    with (
        patch("src.services.retrieval.embedding_service.get_embedding", return_value=[0.1] * 768),
        patch("src.services.retrieval.permission_engine.has_permission", return_value=False),
        patch("src.services.retrieval.permission_engine.has_any_permission", return_value=False),
    ):
        assert retrieval_service.search(db_session, org.id, "help", top_k=100, actor=agent) == []


def test_retrieval_rejects_foreign_parent_even_if_vector_tenant_matches(
    db_session, knowledge_fixture
):
    org, agent, _, _ = knowledge_fixture
    other_org, other = _setup_org_and_agent(db_session, "Foreign", "foreign@bounds.test")
    article = KBArticle(
        organization_id=other_org.id,
        author_id=other.id,
        title="Foreign secret",
        slug="foreign",
        content="Foreign secret",
        status=KBArticleStatus.PUBLISHED,
        visibility=VisibilityLevel.PUBLIC,
    )
    db_session.add(article)
    db_session.flush()
    db_session.add(
        KnowledgeVector(
            organization_id=org.id,
            knowledge_article_id=article.id,
            source_type=KnowledgeSourceType.KB_ARTICLE,
            embedding=[0.1] * 768,
            title="Foreign secret",
            content="Foreign secret",
        )
    )
    db_session.commit()
    with patch("src.services.retrieval.embedding_service.get_embedding", return_value=[0.1] * 768):
        result = retrieval_service.search(db_session, org.id, "help", top_k=100, actor=agent)
    assert "Foreign secret" not in [row["title"] for row in result]


def test_customer_cannot_override_article_filters_or_read_versions(client, knowledge_fixture):
    _, _, customer, articles = knowledge_fixture
    app.dependency_overrides[get_current_user] = lambda: customer
    response = client.get("/api/v1/knowledge/articles?status=DRAFT&visibility=INTERNAL")
    assert response.status_code == 200
    assert response.json()["items"] == []
    for key, article in articles.items():
        response = client.get(f"/api/v1/knowledge/articles/{article.id}")
        assert response.status_code == (200 if key == "PUBLIC-PUBLISHED" else 404)
    public_id = articles["PUBLIC-PUBLISHED"].id
    assert client.get(f"/api/v1/knowledge/articles/{public_id}/versions").status_code == 403
    assert (
        client.post(
            "/api/v1/knowledge/categories", json={"name": "Injected", "slug": "injected"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/knowledge/articles/{public_id}/workflow", json={"status": "DRAFT"}
        ).status_code
        == 403
    )


def test_agent_cannot_read_other_authors_restricted_articles(client, db_session, knowledge_fixture):
    org, _, customer, articles = knowledge_fixture
    customer.role = UserRole.AGENT
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: customer
    response = client.get("/api/v1/knowledge/articles")
    assert all(
        row["visibility"] not in ["PRIVATE_TEAM", "DEPARTMENT"] for row in response.json()["items"]
    )
    for visibility in ["PRIVATE_TEAM", "DEPARTMENT"]:
        article_id = articles[f"{visibility}-PUBLISHED"].id
        assert client.get(f"/api/v1/knowledge/articles/{article_id}").status_code == 404
    with patch("src.services.retrieval.embedding_service.get_embedding", return_value=[0.1] * 768):
        result = retrieval_service.search(db_session, org.id, "help", top_k=100, actor=customer)
    assert not any(row["title"].startswith(("PRIVATE_TEAM", "DEPARTMENT")) for row in result)


def test_chat_does_not_include_private_knowledge(client, knowledge_fixture):
    _, _, customer, _ = knowledge_fixture
    app.dependency_overrides[get_current_user] = lambda: customer
    with (
        patch("src.services.retrieval.embedding_service.get_embedding", return_value=[0.1] * 768),
        patch("src.services.ai_copilot.ai_copilot_service.model") as model,
    ):
        model.generate_content.return_value = MagicMock(text="Public answer [1]")
        response = client.post("/api/v1/ai/ask", json={"query": "help"})
    assert response.status_code == 200
    assert [row["title"] for row in response.json()["citations"]] == ["PUBLIC-PUBLISHED"]
    prompt = model.generate_content.call_args.args[0]
    assert "Content PUBLIC-PUBLISHED" in prompt
    assert "Content INTERNAL" not in prompt
    assert "Internal document secret" not in prompt


def test_missing_embeddings_never_fabricate_vectors():
    provider = UnconfiguredEmbeddingProvider()
    with pytest.raises(ServiceUnavailableException):
        provider.get_embedding("Private input")
    with pytest.raises(ServiceUnavailableException):
        provider.get_embeddings(["Private input"])


@pytest.mark.parametrize("bad_vector", [[0.0] * 768, [0.1] * 2, [float("nan")] * 768])
def test_invalid_provider_embedding_is_an_explicit_failure(bad_vector):
    provider = GeminiEmbeddingProvider("test-key")
    with patch(
        "src.services.embeddings.GeminiEmbeddingProvider._embed",
        return_value=MagicMock(embeddings=[MagicMock(values=bad_vector)]),
    ):
        with pytest.raises(ServiceUnavailableException):
            provider.get_embedding("Private input")


def test_provider_failure_never_returns_a_successful_embedding():
    provider = GeminiEmbeddingProvider("test-key")
    with patch(
        "src.services.embeddings.GeminiEmbeddingProvider._embed",
        side_effect=RuntimeError("secret payload"),
    ):
        with pytest.raises(ServiceUnavailableException, match="unavailable"):
            provider.get_embedding("Private input")


def test_documents_are_not_public_or_customer_accessible(client, knowledge_fixture):
    _, _, customer, _ = knowledge_fixture
    assert client.get("/static/uploads/documents/private.txt").status_code == 404
    app.dependency_overrides[get_current_user] = lambda: customer
    assert client.get("/api/v1/documents").status_code == 403


def test_download_requires_tenant_and_read_permission(
    client, db_session, knowledge_fixture, tmp_path, monkeypatch
):
    org, agent, customer, _ = knowledge_fixture
    from src.services.storage import document_storage_provider

    monkeypatch.setattr(document_storage_provider, "upload_dir", str(tmp_path))
    (tmp_path / "private.txt").write_text("Private knowledge")
    doc = db_session.query(Document).filter(Document.organization_id == org.id).first()
    app.dependency_overrides[get_current_user] = lambda: agent
    response = client.get(f"/api/v1/documents/{doc.id}/download")
    assert response.status_code == 200
    assert response.content == b"Private knowledge"
    assert response.headers["cache-control"] == "private, no-store"
    _, foreign = _setup_org_and_agent(db_session, "Foreign", "foreign-doc@bounds.test")
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: foreign
    assert client.get(f"/api/v1/documents/{doc.id}/download").status_code == 404
    app.dependency_overrides[get_current_user] = lambda: customer
    assert client.get(f"/api/v1/documents/{doc.id}/download").status_code == 403
