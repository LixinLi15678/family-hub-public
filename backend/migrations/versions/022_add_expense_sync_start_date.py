"""add expense sync start date

Revision ID: 022_add_expense_sync_start_date
Revises: 021_add_mail_todo_accounts
Create Date: 2026-05-13 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "022_add_expense_sync_start_date"
down_revision = "021_add_mail_todo_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("expense_sync_connections")}
    if "sync_start_date" not in columns:
        op.add_column("expense_sync_connections", sa.Column("sync_start_date", sa.Date(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("expense_sync_connections")}
    if "sync_start_date" in columns:
        op.drop_column("expense_sync_connections", "sync_start_date")
