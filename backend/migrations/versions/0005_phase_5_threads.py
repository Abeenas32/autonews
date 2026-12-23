"""phase 5: story threads for timelines

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "story_threads",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "timeline",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("timeline_story_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_story_threads")),
    )
    op.add_column("stories", sa.Column("thread_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_stories_thread_id"),
        "stories",
        "story_threads",
        ["thread_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_stories_thread_id"), "stories", ["thread_id"])
    op.execute("ALTER TABLE story_threads ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_stories_thread_id"), table_name="stories")
    op.drop_constraint(op.f("fk_stories_thread_id"), "stories", type_="foreignkey")
    op.drop_column("stories", "thread_id")
    op.drop_table("story_threads")
