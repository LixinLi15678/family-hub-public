"""Add expense sync logs

Revision ID: 018_expense_sync_logs
Revises: 017_expense_sync_connections
Create Date: 2026-05-12 16:45:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "018_expense_sync_logs"
down_revision = "017_expense_sync_connections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "expense_sync_logs" not in tables:
        op.create_table(
            "expense_sync_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("family_id", sa.Integer(), sa.ForeignKey("families.id"), nullable=False),
            sa.Column("connection_id", sa.Integer(), sa.ForeignKey("expense_sync_connections.id"), nullable=False),
            sa.Column("batch_id", sa.Integer(), sa.ForeignKey("expense_import_batches.id", ondelete="SET NULL"), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="success"),
            sa.Column("provider", sa.String(length=30), nullable=False),
            sa.Column("started_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("fetched_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("message", sa.String(length=255), nullable=True),
            sa.Column("raw_data", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        )
        op.create_index("ix_expense_sync_logs_family_id", "expense_sync_logs", ["family_id"])
        op.create_index("ix_expense_sync_logs_connection_id", "expense_sync_logs", ["connection_id"])
        op.create_index("ix_expense_sync_logs_batch_id", "expense_sync_logs", ["batch_id"])
        op.create_index("ix_expense_sync_logs_connection_created", "expense_sync_logs", ["connection_id", "created_at"])
        op.create_index("ix_expense_sync_logs_family_created", "expense_sync_logs", ["family_id", "created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "expense_sync_logs" in tables:
        op.drop_index("ix_expense_sync_logs_family_created", table_name="expense_sync_logs")
        op.drop_index("ix_expense_sync_logs_connection_created", table_name="expense_sync_logs")
        op.drop_index("ix_expense_sync_logs_batch_id", table_name="expense_sync_logs")
        op.drop_index("ix_expense_sync_logs_connection_id", table_name="expense_sync_logs")
        op.drop_index("ix_expense_sync_logs_family_id", table_name="expense_sync_logs")
        op.drop_table("expense_sync_logs")
