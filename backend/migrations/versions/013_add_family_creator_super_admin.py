"""Add family creator and super admin role

Revision ID: 013_family_creator_super_admin
Revises: 012_add_user_ai_agent_name
Create Date: 2026-05-08 14:05:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text


revision = "013_family_creator_super_admin"
down_revision = "012_add_user_ai_agent_name"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("families")}

    if "created_by" not in columns:
        op.add_column(
            "families",
            sa.Column(
                "created_by",
                sa.Integer(),
                sa.ForeignKey("users.id", name="fk_families_created_by_users", use_alter=True),
                nullable=True,
            ),
        )

    # Backfill each existing family creator as the earliest admin, falling back to earliest member.
    bind.execute(text("""
        UPDATE families f
        SET created_by = (
            SELECT u.id
            FROM users u
            WHERE u.family_id = f.id
            ORDER BY CASE WHEN u.role = 'admin' THEN 0 ELSE 1 END, u.created_at ASC, u.id ASC
            LIMIT 1
        )
        WHERE f.created_by IS NULL
    """))

    bind.execute(text("""
        UPDATE users u
        SET role = 'super_admin'
        FROM families f
        WHERE f.created_by = u.id
    """))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("families")}
    if "created_by" in columns:
        bind.execute(text("UPDATE users SET role = 'admin' WHERE role = 'super_admin'"))
        op.drop_column("families", "created_by")
