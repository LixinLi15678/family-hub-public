"""Schemas for email-to-todo automation."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from app.schemas.chore import UserBriefResponse


class MailTodoAccountCreate(BaseModel):
    provider: str = Field(..., pattern="^(gmail|qq|163)$")
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=512)
    assigned_to: int
    is_enabled: bool = True
    unread_only: bool = True


class MailTodoAccountUpdate(BaseModel):
    password: Optional[str] = Field(None, min_length=1, max_length=512)
    assigned_to: Optional[int] = None
    is_enabled: Optional[bool] = None
    unread_only: Optional[bool] = None


class MailTodoAccountResponse(BaseModel):
    id: int
    family_id: int
    created_by: int
    assigned_to: int
    assigned_to_user: Optional[UserBriefResponse] = None
    provider: str
    email: EmailStr
    imap_host: str
    imap_port: int
    is_enabled: bool
    unread_only: bool
    last_sync_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MailTodoSyncResponse(BaseModel):
    account_id: int
    checked_count: int
    created_count: int
    skipped_count: int
    error_count: int
    message: str


class MailTodoProviderInfo(BaseModel):
    provider: str
    label: str
    imap_host: str
    imap_port: int
    credential_hint: str
