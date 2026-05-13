"""add expense import ignore rules

Revision ID: 023_import_ignore_rules
Revises: 022_add_expense_sync_start_date
Create Date: 2026-05-13 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "023_import_ignore_rules"
down_revision = "022_add_expense_sync_start_date"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if not bind.dialect.has_table(bind, "expense_import_ignore_rules"):
        op.create_table(
            "expense_import_ignore_rules",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("family_id", sa.Integer(), nullable=False),
            sa.Column("merchant_key", sa.String(length=160), nullable=False),
            sa.Column("display_merchant", sa.String(length=255), nullable=False),
            sa.Column("reason", sa.String(length=255), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("match_count", sa.Integer(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.ForeignKeyConstraint(["family_id"], ["families.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("family_id", "merchant_key", name="uq_expense_import_ignore_rule_family_key"),
        )
        op.create_index(op.f("ix_expense_import_ignore_rules_family_id"), "expense_import_ignore_rules", ["family_id"], unique=False)
        op.create_index("ix_expense_import_ignore_rules_family_active", "expense_import_ignore_rules", ["family_id", "is_active"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.has_table(bind, "expense_import_ignore_rules"):
        op.drop_index("ix_expense_import_ignore_rules_family_active", table_name="expense_import_ignore_rules")
        op.drop_index(op.f("ix_expense_import_ignore_rules_family_id"), table_name="expense_import_ignore_rules")
        op.drop_table("expense_import_ignore_rules")
