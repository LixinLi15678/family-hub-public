"""Add ai_memories table for AI agent long-term memory

Revision ID: 011_add_ai_memories
Revises: 010_add_exchange_rate_daily
Create Date: 2026-05-07 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "011_add_ai_memories"
down_revision = "010_add_exchange_rate_daily"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "ai_memories" in inspector.get_table_names():
        return

    op.create_table(
        "ai_memories",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("family_id", sa.Integer(), sa.ForeignKey("families.id"), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_memories_family_id", "ai_memories", ["family_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "ai_memories" not in inspector.get_table_names():
        return
    op.drop_index("ix_ai_memories_family_id", table_name="ai_memories")
    op.drop_table("ai_memories")
