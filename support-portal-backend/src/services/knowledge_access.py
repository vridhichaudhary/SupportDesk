"""Shared article visibility policy for direct reads and AI retrieval."""

from sqlalchemy import and_, or_

from src.core.exceptions import NotFoundException
from src.models import KBArticle, KBArticleStatus, User, UserRole, VisibilityLevel


def article_access_filter(actor: User | None):
    public = KBArticle.visibility == VisibilityLevel.PUBLIC
    published = KBArticle.status == KBArticleStatus.PUBLISHED
    if actor is None or actor.role == UserRole.CUSTOMER:
        return and_(public, published)
    if actor.role in (UserRole.OWNER, UserRole.ADMIN):
        return True
    # Team/department audience links do not exist yet. Do not infer access.
    return or_(
        KBArticle.visibility.in_(
            [VisibilityLevel.PUBLIC, VisibilityLevel.INTERNAL, VisibilityLevel.ORGANIZATION]
        ),
        KBArticle.author_id == actor.id,
    )


def require_article_access(db, article_id, actor: User):
    article = (
        db.query(KBArticle)
        .filter(
            KBArticle.id == article_id,
            KBArticle.organization_id == actor.organization_id,
            KBArticle.deleted_at.is_(None),
            article_access_filter(actor),
        )
        .first()
    )
    if article is None:
        raise NotFoundException("Article not found")
    return article
