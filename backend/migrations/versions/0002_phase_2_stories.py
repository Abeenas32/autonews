"""phase 2: embeddings, stories and feedback

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import HALFVEC

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("coverage_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("summarized_coverage", sa.Integer(), server_default="1", nullable=False),
        # halfvec takes half the space of vector; Supabase's free tier ends at 500 MB.
        sa.Column("centroid", HALFVEC(768), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stories")),
    )
    op.create_index(op.f("ix_stories_last_updated"), "stories", ["last_updated"])
    op.create_table(
        "feedback",
        sa.Column("story_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("rating IN (-1, 1)", name=op.f("ck_feedback_rating")),
        sa.ForeignKeyConstraint(
            ["story_id"], ["stories.id"], name=op.f("fk_feedback_story_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("story_id", name=op.f("pk_feedback")),
    )
    op.add_column("articles", sa.Column("embedding", HALFVEC(768), nullable=True))
    op.add_column("articles", sa.Column("embedding_model", sa.String(length=120), nullable=True))
    op.add_column("articles", sa.Column("story_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_articles_story_id"),
        "articles",
        "stories",
        ["story_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_articles_story_id"), "articles", ["story_id"])
    for table in ("stories", "feedback"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_articles_story_id"), table_name="articles")
    op.drop_constraint(op.f("fk_articles_story_id"), "articles", type_="foreignkey")
    for column in ("story_id", "embedding_model", "embedding"):
        op.drop_column("articles", column)
    op.drop_table("feedback")
    op.drop_table("stories")
