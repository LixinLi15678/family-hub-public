"""Add import review rules and suggestion metadata

Revision ID: 016_import_review_rules
Revises: 015_expense_import_center
Create Date: 2026-05-12 02:05:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "016_import_review_rules"
down_revision = "015_expense_import_center"
branch_labels = None
depends_on = None


def _columns(inspector, table: str) -> set[str]:
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "expense_merchant_rules" not in tables:
        op.create_table(
            "expense_merchant_rules",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("family_id", sa.Integer(), sa.ForeignKey("families.id"), nullable=False),
            sa.Column("merchant_key", sa.String(length=160), nullable=False),
            sa.Column("display_merchant", sa.String(length=255), nullable=False),
            sa.Column("category_id", sa.Integer(), sa.ForeignKey("expense_categories.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("confidence", sa.Numeric(4, 2), nullable=False, server_default="0.95"),
            sa.Column("match_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.UniqueConstraint("family_id", "merchant_key", name="uq_expense_merchant_rule_family_key"),
        )
        op.create_index("ix_expense_merchant_rules_family_id", "expense_merchant_rules", ["family_id"])
        op.create_index("ix_expense_merchant_rules_family_active", "expense_merchant_rules", ["family_id", "is_active"])

    if "expense_import_rows" in tables:
        cols = _columns(inspector, "expense_import_rows")
        if "suggestion_source" not in cols:
            op.add_column("expense_import_rows", sa.Column("suggestion_source", sa.String(length=30), nullable=False, server_default="fallback"))
        if "suggestion_confidence" not in cols:
            op.add_column("expense_import_rows", sa.Column("suggestion_confidence", sa.Numeric(4, 2), nullable=False, server_default="0.50"))
        if "needs_review" not in cols:
            op.add_column("expense_import_rows", sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "expense_import_rows" in tables:
        cols = _columns(inspector, "expense_import_rows")
        if "needs_review" in cols:
            op.drop_column("expense_import_rows", "needs_review")
        if "suggestion_confidence" in cols:
            op.drop_column("expense_import_rows", "suggestion_confidence")
        if "suggestion_source" in cols:
            op.drop_column("expense_import_rows", "suggestion_source")

    if "expense_merchant_rules" in tables:
        op.drop_index("ix_expense_merchant_rules_family_active", table_name="expense_merchant_rules")
        op.drop_index("ix_expense_merchant_rules_family_id", table_name="expense_merchant_rules")
        op.drop_table("expense_merchant_rules")
