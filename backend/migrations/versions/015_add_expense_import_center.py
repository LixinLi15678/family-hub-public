"""Add expense import center

Revision ID: 015_expense_import_center
Revises: 014_shop_categories_themes
Create Date: 2026-05-09 23:58:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "015_expense_import_center"
down_revision = "014_shop_categories_themes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "expense_import_batches" not in tables:
        op.create_table(
            "expense_import_batches",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("family_id", sa.Integer(), sa.ForeignKey("families.id"), nullable=False),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("source", sa.String(length=30), nullable=False, server_default="unknown"),
            sa.Column("filename", sa.String(length=255), nullable=True),
            sa.Column("file_type", sa.String(length=20), nullable=False, server_default="csv"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("valid_rows", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_rows", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("imported_rows", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("imported_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_expense_import_batches_family_id", "expense_import_batches", ["family_id"])
        op.create_index("ix_expense_import_batches_created_by", "expense_import_batches", ["created_by"])

    if "expense_import_rows" not in tables:
        op.create_table(
            "expense_import_rows",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("batch_id", sa.Integer(), sa.ForeignKey("expense_import_batches.id"), nullable=False),
            sa.Column("row_index", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("expense_id", sa.Integer(), sa.ForeignKey("expenses.id"), nullable=True),
            sa.Column("transaction_date", sa.Date(), nullable=True),
            sa.Column("amount", sa.Numeric(12, 2), nullable=True),
            sa.Column("currency_code", sa.String(length=3), nullable=False, server_default="CNY"),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("merchant", sa.String(length=255), nullable=True),
            sa.Column("external_id", sa.String(length=128), nullable=True),
            sa.Column("fingerprint", sa.String(length=64), nullable=True),
            sa.Column("suggested_category_id", sa.Integer(), sa.ForeignKey("expense_categories.id"), nullable=True),
            sa.Column("suggested_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("duplicate_status", sa.String(length=20), nullable=False, server_default="none"),
            sa.Column("duplicate_expense_id", sa.Integer(), sa.ForeignKey("expenses.id"), nullable=True),
            sa.Column("error_message", sa.String(length=255), nullable=True),
            sa.Column("raw_data", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.UniqueConstraint("batch_id", "row_index", name="uq_expense_import_row_index"),
        )
        op.create_index("ix_expense_import_rows_batch_id", "expense_import_rows", ["batch_id"])
        op.create_index("ix_expense_import_rows_expense_id", "expense_import_rows", ["expense_id"])
        op.create_index("ix_expense_import_rows_fingerprint", "expense_import_rows", ["fingerprint"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "expense_import_rows" in tables:
        op.drop_index("ix_expense_import_rows_fingerprint", table_name="expense_import_rows")
        op.drop_index("ix_expense_import_rows_expense_id", table_name="expense_import_rows")
        op.drop_index("ix_expense_import_rows_batch_id", table_name="expense_import_rows")
        op.drop_table("expense_import_rows")

    if "expense_import_batches" in tables:
        op.drop_index("ix_expense_import_batches_created_by", table_name="expense_import_batches")
        op.drop_index("ix_expense_import_batches_family_id", table_name="expense_import_batches")
        op.drop_table("expense_import_batches")
