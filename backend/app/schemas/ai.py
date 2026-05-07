"""
Pydantic schemas for the AI agent endpoints.
"""
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """A single turn in the conversation (sent from frontend)."""
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str


class ExpenseProposal(BaseModel):
    """
    A proposed expense action awaiting user confirmation.
    The frontend stores this in Vue state; the confirm endpoint accepts it back verbatim.
    """
    amount: float
    currency_code: str = "CNY"
    category_name: str
    description: Optional[str] = None
    expense_date: str  # YYYY-MM-DD
    is_big_expense: bool = False
    split_only: bool = False
    splits: Optional[List[dict]] = None  # [{user_id: int, share_amount: float}]
    payer_user_id: Optional[int] = None


class ChatRequest(BaseModel):
    """Request body for /ai-agent/chat."""
    messages: List[ChatMessage]


class ChatResponse(BaseModel):
    """Response from /ai-agent/chat."""
    reply: str
    pending_action: Optional[ExpenseProposal] = None
    memory_saved: bool = False


class ConfirmExpenseRequest(BaseModel):
    """Request body for /ai-agent/confirm-expense — echoes the proposal back."""
    proposal: ExpenseProposal


class ConfirmExpenseResponse(BaseModel):
    """Response from /ai-agent/confirm-expense."""
    expense_id: int
    message: str = "支出已记录"


class MemoryResponse(BaseModel):
    """Single AI memory record."""
    id: int
    content: str
    created_at: datetime

    class Config:
        from_attributes = True
