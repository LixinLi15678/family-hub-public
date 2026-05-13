"""add plaid sync tokens

Revision ID: 020_add_plaid_sync_tokens
Revises: 019_sync_owner_provider_shells
Create Date: 2026-05-13 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "020_add_plaid_sync_tokens"
down_revision = "019_sync_owner_provider_shells"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("expense_sync_connections", sa.Column("access_token", sa.String(length=512), nullable=True))
    op.add_column("expense_sync_connections", sa.Column("provider_item_id", sa.String(length=128), nullable=True))


def downgrade() -> None:
    op.drop_column("expense_sync_connections", "provider_item_id")
    op.drop_column("expense_sync_connections", "access_token")
