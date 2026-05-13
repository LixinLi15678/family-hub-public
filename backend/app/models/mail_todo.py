"""Email-to-todo automation models."""
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class MailTodoAccount(Base):
    """IMAP mailbox configuration used to generate todos from email."""
    __tablename__ = "mail_todo_accounts"
    __table_args__ = (
        UniqueConstraint("family_id", "provider", "email", name="uq_mail_todo_account_family_provider_email"),
        Index("ix_mail_todo_accounts_family_enabled", "family_id", "is_enabled"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    assigned_to: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    imap_host: Mapped[str] = mapped_column(String(255), nullable=False)
    imap_port: Mapped[int] = mapped_column(Integer, nullable=False, default=993)
    encrypted_password: Mapped[str] = mapped_column(Text, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    unread_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    creator = relationship("User", foreign_keys=[created_by])
    assignee = relationship("User", foreign_keys=[assigned_to])
    processed_messages = relationship("MailTodoMessage", back_populates="account")


class MailTodoMessage(Base):
    """Processed mail message for dedupe and audit."""
    __tablename__ = "mail_todo_messages"
    __table_args__ = (
        UniqueConstraint("account_id", "message_key", name="uq_mail_todo_message_account_key"),
        Index("ix_mail_todo_messages_family_created", "family_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("mail_todo_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    todo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("todos.id", ondelete="SET NULL"), nullable=True, index=True)
    message_key: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sender: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    should_create_todo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    account = relationship("MailTodoAccount", back_populates="processed_messages")
    todo = relationship("Todo")
