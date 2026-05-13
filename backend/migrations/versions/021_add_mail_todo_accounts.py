"""add mail todo accounts

Revision ID: 021_add_mail_todo_accounts
Revises: 020_add_plaid_sync_tokens
Create Date: 2026-05-13 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "021_add_mail_todo_accounts"
down_revision = "020_add_plaid_sync_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.has_table(bind, "mail_todo_accounts") and bind.dialect.has_table(bind, "mail_todo_messages"):
        return

    if not bind.dialect.has_table(bind, "mail_todo_accounts"):
        op.create_table(
            "mail_todo_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("family_id", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("assigned_to", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("imap_host", sa.String(length=255), nullable=False),
        sa.Column("imap_port", sa.Integer(), nullable=False),
        sa.Column("encrypted_password", sa.Text(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("unread_only", sa.Boolean(), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("family_id", "provider", "email", name="uq_mail_todo_account_family_provider_email"),
    )
        op.create_index("ix_mail_todo_accounts_family_enabled", "mail_todo_accounts", ["family_id", "is_enabled"], unique=False)
        op.create_index(op.f("ix_mail_todo_accounts_assigned_to"), "mail_todo_accounts", ["assigned_to"], unique=False)
        op.create_index(op.f("ix_mail_todo_accounts_created_by"), "mail_todo_accounts", ["created_by"], unique=False)
        op.create_index(op.f("ix_mail_todo_accounts_family_id"), "mail_todo_accounts", ["family_id"], unique=False)

    if not bind.dialect.has_table(bind, "mail_todo_messages"):
        op.create_table(
            "mail_todo_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("family_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("todo_id", sa.Integer(), nullable=True),
        sa.Column("message_key", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("sender", sa.String(length=255), nullable=True),
        sa.Column("received_at", sa.DateTime(), nullable=True),
        sa.Column("should_create_todo", sa.Boolean(), nullable=False),
        sa.Column("ai_reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["mail_todo_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"]),
        sa.ForeignKeyConstraint(["todo_id"], ["todos.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "message_key", name="uq_mail_todo_message_account_key"),
    )
        op.create_index("ix_mail_todo_messages_family_created", "mail_todo_messages", ["family_id", "created_at"], unique=False)
        op.create_index(op.f("ix_mail_todo_messages_account_id"), "mail_todo_messages", ["account_id"], unique=False)
        op.create_index(op.f("ix_mail_todo_messages_family_id"), "mail_todo_messages", ["family_id"], unique=False)
        op.create_index(op.f("ix_mail_todo_messages_todo_id"), "mail_todo_messages", ["todo_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_mail_todo_messages_todo_id"), table_name="mail_todo_messages")
    op.drop_index(op.f("ix_mail_todo_messages_family_id"), table_name="mail_todo_messages")
    op.drop_index(op.f("ix_mail_todo_messages_account_id"), table_name="mail_todo_messages")
    op.drop_index("ix_mail_todo_messages_family_created", table_name="mail_todo_messages")
    op.drop_table("mail_todo_messages")
    op.drop_index(op.f("ix_mail_todo_accounts_family_id"), table_name="mail_todo_accounts")
    op.drop_index(op.f("ix_mail_todo_accounts_created_by"), table_name="mail_todo_accounts")
    op.drop_index(op.f("ix_mail_todo_accounts_assigned_to"), table_name="mail_todo_accounts")
    op.drop_index("ix_mail_todo_accounts_family_enabled", table_name="mail_todo_accounts")
    op.drop_table("mail_todo_accounts")
