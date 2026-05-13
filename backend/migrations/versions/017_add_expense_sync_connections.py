"""Add expense sync connections

Revision ID: 017_expense_sync_connections
Revises: 016_import_review_rules
Create Date: 2026-05-12 15:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "017_expense_sync_connections"
down_revision = "016_import_review_rules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "expense_sync_connections" not in tables:
        op.create_table(
            "expense_sync_connections",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("family_id", sa.Integer(), sa.ForeignKey("families.id"), nullable=False),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("owner_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("configured_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("setup_source", sa.String(length=20), nullable=False, server_default="self"),
            sa.Column("provider", sa.String(length=30), nullable=False, server_default="manual"),
            sa.Column("institution_name", sa.String(length=120), nullable=False),
            sa.Column("account_name", sa.String(length=120), nullable=False),
            sa.Column("account_mask", sa.String(length=10), nullable=True),
            sa.Column("external_account_id", sa.String(length=128), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
            sa.Column("sync_cursor", sa.String(length=255), nullable=True),
            sa.Column("last_sync_at", sa.DateTime(), nullable=True),
            sa.Column("last_error", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.UniqueConstraint("family_id", "owner_user_id", "provider", "external_account_id", name="uq_expense_sync_connection_owner_provider_account"),
        )
        op.create_index("ix_expense_sync_connections_family_id", "expense_sync_connections", ["family_id"])
        op.create_index("ix_expense_sync_connections_created_by", "expense_sync_connections", ["created_by"])
        op.create_index("ix_expense_sync_connections_owner_user_id", "expense_sync_connections", ["owner_user_id"])
        op.create_index("ix_expense_sync_connections_configured_by", "expense_sync_connections", ["configured_by"])
        op.create_index("ix_expense_sync_connections_family_status", "expense_sync_connections", ["family_id", "status"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "expense_sync_connections" in tables:
        op.drop_index("ix_expense_sync_connections_family_status", table_name="expense_sync_connections")
        op.drop_index("ix_expense_sync_connections_configured_by", table_name="expense_sync_connections")
        op.drop_index("ix_expense_sync_connections_owner_user_id", table_name="expense_sync_connections")
        op.drop_index("ix_expense_sync_connections_created_by", table_name="expense_sync_connections")
        op.drop_index("ix_expense_sync_connections_family_id", table_name="expense_sync_connections")
        op.drop_table("expense_sync_connections")
