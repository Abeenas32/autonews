"""phase 3: watchlist, alerts and digests

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import HALFVEC

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _now(name: str) -> sa.Column[Any]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "watchlist",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("term", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("embedding", HALFVEC(768), nullable=True),
        sa.Column("embedding_model", sa.String(length=120), nullable=True),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_watchlist")),
    )
    op.create_index(
        "uq_watchlist_term_lower", "watchlist", [sa.literal_column("lower(term)")], unique=True
    )
    op.create_table(
        "alerts",
        sa.Column("watchlist_id", sa.Integer(), nullable=False),
        sa.Column("story_id", sa.Integer(), nullable=False),
        sa.Column("importance", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column("notify", sa.Boolean(), nullable=False),
        _now("created_at"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["watchlist_id"],
            ["watchlist.id"],
            name=op.f("fk_alerts_watchlist_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["story_id"], ["stories.id"], name=op.f("fk_alerts_story_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("watchlist_id", "story_id", name=op.f("pk_alerts")),
    )
    op.create_index(op.f("ix_alerts_story_id"), "alerts", ["story_id"])
    op.create_table(
        "digests",
        sa.Column("day", sa.Date(), nullable=False),
        _now("sent_at"),
        sa.PrimaryKeyConstraint("day", name=op.f("pk_digests")),
    )
    for table in ("watchlist", "alerts", "digests"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("digests")
    op.drop_table("alerts")
    op.drop_table("watchlist")
