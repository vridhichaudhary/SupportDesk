"""Add saved ticket filters, explicit ticket links and internal mentions."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision = "d2f3a4b5c6d7"
down_revision = "c1a8f9b2d4e6"
branch_labels = None
depends_on = None


def upgrade():
    uuid = sa.UUID(as_uuid=True)
    op.create_table(
        "saved_ticket_filters",
        sa.Column("id", uuid, primary_key=True),
        sa.Column(
            "organization_id",
            uuid,
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column(
            "filters_json", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "user_id", "name", name="uq_saved_ticket_filter_owner_name"
        ),
    )
    op.create_index(
        "ix_saved_ticket_filter_owner", "saved_ticket_filters", ["organization_id", "user_id"]
    )
    op.create_table(
        "ticket_links",
        sa.Column("id", uuid, primary_key=True),
        sa.Column(
            "organization_id",
            uuid,
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_ticket_id",
            uuid,
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_ticket_id",
            uuid,
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_by_id", uuid, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("link_type", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "source_ticket_id",
            "target_ticket_id",
            "link_type",
            name="uq_ticket_link_pair",
        ),
        sa.CheckConstraint("source_ticket_id <> target_ticket_id", name="ck_ticket_link_not_self"),
    )
    op.create_index("ix_ticket_link_org", "ticket_links", ["organization_id"])
    op.create_table(
        "ticket_mentions",
        sa.Column("id", uuid, primary_key=True),
        sa.Column(
            "organization_id",
            uuid,
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ticket_id", uuid, sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "thread_id",
            uuid,
            sa.ForeignKey("ticket_threads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "mentioned_user_id", uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_by_id", uuid, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("thread_id", "mentioned_user_id", name="uq_ticket_mention_thread_user"),
    )
    op.create_index(
        "ix_ticket_mention_inbox",
        "ticket_mentions",
        ["organization_id", "mentioned_user_id", "created_at"],
    )


def downgrade():
    op.drop_table("ticket_mentions")
    op.drop_table("ticket_links")
    op.drop_table("saved_ticket_filters")
