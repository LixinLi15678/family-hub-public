"""Add sync owner/configurer fields and owner-scoped uniqueness

Revision ID: 019_sync_owner_provider_shells
Revises: 018_expense_sync_logs
Create Date: 2026-05-12 23:10:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text


revision = "019_sync_owner_provider_shells"
down_revision = "018_expense_sync_logs"
branch_labels = None
depends_on = None


def _columns(inspector, table_name: str) -> set[str]:
    return {column["name"] for column in inspector.get_columns(table_name)}


def _constraints(inspector, table_name: str) -> set[str]:
    return {constraint["name"] for constraint in inspector.get_unique_constraints(table_name) if constraint.get("name")}


def _indexes(inspector, table_name: str) -> set[str]:
    return {index["name"] for index in inspector.get_indexes(table_name) if index.get("name")}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "expense_sync_connections" not in inspector.get_table_names():
        return

    columns = _columns(inspector, "expense_sync_connections")
    if "owner_user_id" not in columns:
        op.add_column("expense_sync_connections", sa.Column("owner_user_id", sa.Integer(), nullable=True))
        op.execute(text("UPDATE expense_sync_connections SET owner_user_id = created_by WHERE owner_user_id IS NULL"))
        op.alter_column("expense_sync_connections", "owner_user_id", nullable=False)
        op.create_foreign_key("fk_expense_sync_connections_owner_user_id_users", "expense_sync_connections", "users", ["owner_user_id"], ["id"])
    if "configured_by" not in columns:
        op.add_column("expense_sync_connections", sa.Column("configured_by", sa.Integer(), nullable=True))
        op.execute(text("UPDATE expense_sync_connections SET configured_by = created_by WHERE configured_by IS NULL"))
        op.create_foreign_key("fk_expense_sync_connections_configured_by_users", "expense_sync_connections", "users", ["configured_by"], ["id"])
    if "setup_source" not in columns:
        op.add_column("expense_sync_connections", sa.Column("setup_source", sa.String(length=20), nullable=False, server_default="self"))

    inspector = inspect(bind)
    indexes = _indexes(inspector, "expense_sync_connections")
    if "ix_expense_sync_connections_owner_user_id" not in indexes:
        op.create_index("ix_expense_sync_connections_owner_user_id", "expense_sync_connections", ["owner_user_id"])
    if "ix_expense_sync_connections_configured_by" not in indexes:
        op.create_index("ix_expense_sync_connections_configured_by", "expense_sync_connections", ["configured_by"])

    constraints = _constraints(inspector, "expense_sync_connections")
    if "uq_expense_sync_connection_provider_account" in constraints:
        op.drop_constraint("uq_expense_sync_connection_provider_account", "expense_sync_connections", type_="unique")
    inspector = inspect(bind)
    constraints = _constraints(inspector, "expense_sync_connections")
    if "uq_expense_sync_connection_owner_provider_account" not in constraints:
        op.create_unique_constraint(
            "uq_expense_sync_connection_owner_provider_account",
            "expense_sync_connections",
            ["family_id", "owner_user_id", "provider", "external_account_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "expense_sync_connections" not in inspector.get_table_names():
        return
    constraints = _constraints(inspector, "expense_sync_connections")
    if "uq_expense_sync_connection_owner_provider_account" in constraints:
        op.drop_constraint("uq_expense_sync_connection_owner_provider_account", "expense_sync_connections", type_="unique")
    if "uq_expense_sync_connection_provider_account" not in constraints:
        op.create_unique_constraint(
            "uq_expense_sync_connection_provider_account",
            "expense_sync_connections",
            ["family_id", "provider", "external_account_id"],
        )
    indexes = _indexes(inspector, "expense_sync_connections")
    if "ix_expense_sync_connections_configured_by" in indexes:
        op.drop_index("ix_expense_sync_connections_configured_by", table_name="expense_sync_connections")
    if "ix_expense_sync_connections_owner_user_id" in indexes:
        op.drop_index("ix_expense_sync_connections_owner_user_id", table_name="expense_sync_connections")
    columns = _columns(inspector, "expense_sync_connections")
    if "setup_source" in columns:
        op.drop_column("expense_sync_connections", "setup_source")
    if "configured_by" in columns:
        op.drop_column("expense_sync_connections", "configured_by")
    if "owner_user_id" in columns:
        op.drop_column("expense_sync_connections", "owner_user_id")
