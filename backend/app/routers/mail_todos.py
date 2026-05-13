"""Email-to-todo automation routes."""
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_db
from app.models.mail_todo import MailTodoAccount
from app.models.user import User
from app.schemas.chore import UserBriefResponse
from app.schemas.common import SuccessResponse
from app.schemas.mail_todo import (
    MailTodoAccountCreate,
    MailTodoAccountResponse,
    MailTodoAccountUpdate,
    MailTodoProviderInfo,
    MailTodoSyncResponse,
)
from app.services.mail_todo_service import (
    PROVIDER_CONFIG,
    _bounded_positive_int,
    encrypt_mail_secret,
    provider_config,
    sync_mail_account,
    test_mail_connection,
)
from app.utils.security import get_current_user

router = APIRouter(prefix="/mail-todos", tags=["Mail Todos"])


def _account_response(account: MailTodoAccount) -> MailTodoAccountResponse:
    response = MailTodoAccountResponse.model_validate(account)
    if account.assignee:
        response.assigned_to_user = UserBriefResponse.model_validate(account.assignee)
    return response


async def _load_account(db: AsyncSession, family_id: int, account_id: int) -> MailTodoAccount:
    account = await db.scalar(
        select(MailTodoAccount)
        .options(selectinload(MailTodoAccount.assignee))
        .where(MailTodoAccount.id == account_id, MailTodoAccount.family_id == family_id)
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="邮箱配置不存在")
    return account


@router.get("/providers", response_model=SuccessResponse[List[MailTodoProviderInfo]])
async def list_mail_todo_providers(current_user: User = Depends(get_current_user)):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    providers = [MailTodoProviderInfo(provider=key, **value) for key, value in PROVIDER_CONFIG.items()]
    return SuccessResponse(data=providers, message="获取成功")


@router.get("/accounts", response_model=SuccessResponse[List[MailTodoAccountResponse]])
async def list_mail_todo_accounts(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    result = await db.execute(
        select(MailTodoAccount)
        .options(selectinload(MailTodoAccount.assignee))
        .where(MailTodoAccount.family_id == current_user.family_id)
        .order_by(MailTodoAccount.created_at.desc())
    )
    return SuccessResponse(data=[_account_response(item) for item in result.scalars().all()], message="获取成功")


@router.post("/accounts", response_model=SuccessResponse[MailTodoAccountResponse], status_code=status.HTTP_201_CREATED)
async def create_mail_todo_account(
    payload: MailTodoAccountCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    config = provider_config(payload.provider)
    assignee = await db.scalar(select(User).where(User.id == payload.assigned_to, User.family_id == current_user.family_id))
    if not assignee:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="指派用户不在当前家庭中")

    existing = await db.scalar(select(MailTodoAccount).where(
        MailTodoAccount.family_id == current_user.family_id,
        MailTodoAccount.provider == payload.provider,
        MailTodoAccount.email == str(payload.email),
    ))
    if existing:
        existing.assigned_to = payload.assigned_to
        existing.encrypted_password = encrypt_mail_secret(payload.password)
        existing.is_enabled = payload.is_enabled
        existing.unread_only = payload.unread_only
        existing.imap_host = config["imap_host"]
        existing.imap_port = config["imap_port"]
        existing.last_error = None
        existing.updated_at = datetime.utcnow()
        await db.flush()
        account = await _load_account(db, current_user.family_id, existing.id)
        return SuccessResponse(data=_account_response(account), message="邮箱配置已更新")

    account = MailTodoAccount(
        family_id=current_user.family_id,
        created_by=current_user.id,
        assigned_to=payload.assigned_to,
        provider=payload.provider,
        email=str(payload.email),
        imap_host=config["imap_host"],
        imap_port=config["imap_port"],
        encrypted_password=encrypt_mail_secret(payload.password),
        is_enabled=payload.is_enabled,
        unread_only=payload.unread_only,
    )
    db.add(account)
    await db.flush()
    account = await _load_account(db, current_user.family_id, account.id)
    return SuccessResponse(data=_account_response(account), message="邮箱配置已保存")


@router.patch("/accounts/{account_id}", response_model=SuccessResponse[MailTodoAccountResponse])
async def update_mail_todo_account(
    account_id: int,
    payload: MailTodoAccountUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    account = await _load_account(db, current_user.family_id, account_id)
    if payload.assigned_to is not None:
        assignee = await db.scalar(select(User).where(User.id == payload.assigned_to, User.family_id == current_user.family_id))
        if not assignee:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="指派用户不在当前家庭中")
        account.assigned_to = payload.assigned_to
    if payload.password:
        account.encrypted_password = encrypt_mail_secret(payload.password)
        account.last_error = None
    if payload.is_enabled is not None:
        account.is_enabled = payload.is_enabled
    if payload.unread_only is not None:
        account.unread_only = payload.unread_only
    account.updated_at = datetime.utcnow()
    await db.flush()
    account = await _load_account(db, current_user.family_id, account.id)
    return SuccessResponse(data=_account_response(account), message="邮箱配置已更新")


@router.delete("/accounts/{account_id}", response_model=SuccessResponse[dict])
async def delete_mail_todo_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    account = await _load_account(db, current_user.family_id, account_id)
    await db.delete(account)
    return SuccessResponse(data={"deleted_id": account_id}, message="邮箱配置已删除")


@router.post("/accounts/{account_id}/test", response_model=SuccessResponse[dict])
async def test_account_connection(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    account = await _load_account(db, current_user.family_id, account_id)
    try:
        from app.services.mail_todo_service import decrypt_mail_secret
        await test_mail_connection(account, decrypt_mail_secret(account.encrypted_password))
        account.last_error = None
        account.updated_at = datetime.utcnow()
        await db.flush()
        return SuccessResponse(data={"ok": True}, message="邮箱连接成功")
    except Exception as exc:
        account.last_error = str(exc)[:255]
        account.updated_at = datetime.utcnow()
        await db.flush()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=account.last_error) from exc


@router.post("/accounts/{account_id}/sync", response_model=SuccessResponse[MailTodoSyncResponse])
async def sync_account_now(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    account = await _load_account(db, current_user.family_id, account_id)
    try:
        limit = _bounded_positive_int(settings.MAIL_TODO_MANUAL_SYNC_LIMIT, 5, maximum=20)
        scan_limit = _bounded_positive_int(settings.MAIL_TODO_SCAN_LIMIT, 100, minimum=limit, maximum=500)
        result = await sync_mail_account(db, account, limit=limit, scan_limit=scan_limit)
        return SuccessResponse(data=MailTodoSyncResponse(**result.__dict__), message="同步完成")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)[:255]) from exc
