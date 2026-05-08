"""
AI agent routes.

POST /ai-agent/chat        — send a message, receive reply + optional pending action
POST /ai-agent/confirm-expense — execute a confirmed expense proposal
POST /ai-agent/confirm-action  — execute a confirmed generic agent action
GET  /ai-agent/memories    — list family memories
"""
import asyncio
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.schemas.ai import (
    ChatRequest, ChatResponse,
    ConfirmActionRequest, ConfirmActionResponse,
    ConfirmExpenseRequest, ConfirmExpenseResponse,
    MemoryResponse,
)
from app.schemas.common import SuccessResponse
from app.services.ai_agent_service import AiAgentService
from app.utils.security import get_current_user

router = APIRouter(prefix="/ai-agent", tags=["AI Agent"])


@router.post("/chat", response_model=SuccessResponse[ChatResponse])
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Main chat endpoint.

    Accepts the ephemeral conversation history from the frontend plus the new
    user message.  Returns the assistant reply and, when applicable, a pending
    expense proposal that requires explicit confirmation.
    """
    service = AiAgentService(db)
    try:
        # Always respond before nginx/proxy timeouts. Complex prompts can still
        # ask the model, but a slow provider should become a graceful chat reply,
        # not a 504 Gateway Time-out in the browser.
        result = await asyncio.wait_for(
            service.process_chat(current_user, request.messages),
            timeout=settings.AI_AGENT_REQUEST_TIMEOUT_SECONDS,
        )
    except (asyncio.TimeoutError, TimeoutError):
        result = ChatResponse(
            reply=(
                "AI 模型响应超时了，但请求没有执行任何写入。"
                "请稍后重试；如果是复杂操作，可以先拆成更短的一句话。"
            )
        )
    return SuccessResponse(data=result, message="ok")


@router.post(
    "/confirm-expense",
    response_model=SuccessResponse[ConfirmExpenseResponse],
    status_code=status.HTTP_201_CREATED,
)
async def confirm_expense(
    request: ConfirmExpenseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Confirmation-first expense write.

    The frontend echoes back the proposal it received from /chat.
    Only executed after the user explicitly clicks "confirm".
    """
    if not current_user.family_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are not in a family",
        )

    service = AiAgentService(db)
    try:
        expense = await service.execute_expense(current_user, request.proposal)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    return SuccessResponse(
        data=ConfirmExpenseResponse(expense_id=expense.id),
        message="支出已记录",
    )


@router.post(
    "/confirm-action",
    response_model=SuccessResponse[ConfirmActionResponse],
    status_code=status.HTTP_201_CREATED,
)
async def confirm_action(
    request: ConfirmActionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Confirmation-first generic AI write action.

    The model only proposes a structured action. The backend validates and executes
    it after the user explicitly confirms in the frontend.
    """
    if not current_user.family_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are not in a family",
        )

    service = AiAgentService(db)
    try:
        obj_id, message = await service.execute_agent_action(current_user, request.action)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    return SuccessResponse(
        data=ConfirmActionResponse(type=request.action.type, id=obj_id, message=message),
        message=message,
    )


@router.get("/memories", response_model=SuccessResponse[List[MemoryResponse]])
async def get_memories(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all durable memories for the current family."""
    if not current_user.family_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are not in a family",
        )

    service = AiAgentService(db)
    memories = await service.get_memories(current_user.family_id)
    return SuccessResponse(data=memories, message="获取成功")
