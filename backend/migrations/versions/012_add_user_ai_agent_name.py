"""Add per-user AI agent display name

Revision ID: 012_add_user_ai_agent_name
Revises: 011_add_ai_memories
Create Date: 2026-05-08 12:20:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "012_add_user_ai_agent_name"
down_revision = "011_add_ai_memories"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "ai_agent_name" in columns:
        return

    op.add_column(
        "users",
        sa.Column(
            "ai_agent_name",
            sa.String(length=50),
            nullable=False,
            server_default="糯米团子饲养员",
        ),
    )
    op.alter_column("users", "ai_agent_name", server_default=None)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "ai_agent_name" not in columns:
        return
    op.drop_column("users", "ai_agent_name")
