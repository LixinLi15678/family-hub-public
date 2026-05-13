"""Transaction sync routes.

Synced bank/card transactions are converted into ExpenseImportBatch /
ExpenseImportRow records, so they reuse the same pending review, duplicate
protection, merchant rules, and confirm-to-expense flow as file imports.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.expense import ExpenseImportBatch, ExpenseImportRow, ExpenseMerchantRule, ExpenseSyncConnection, ExpenseSyncLog
from app.models.user import User
from app.schemas.common import SuccessResponse
from app.schemas.expense import (
    ExpenseSyncConnectionCreate,
    ExpenseSyncConnectionResponse,
    ExpenseSyncConnectionUpdate,
    ExpenseSyncLogResponse,
    ExpenseSyncRunRequest,
    ExpenseSyncRunResponse,
    ExpenseSyncTransactionInput,
    PlaidExchangeRequest,
    PlaidExchangeResponse,
    PlaidLinkTokenResponse,
)
from app.services.accounting_ai_service import AccountingAiService
from app.services.expense_sync_provider import ExpenseSyncProviderError, ExpenseSyncProviderNotConfigured, get_expense_sync_provider, get_plaid_provider, list_expense_sync_providers
from app.utils.security import get_current_user
from app.routers.expense_imports import (
    _batch_response,
    _existing_duplicate_id,
    _fingerprint,
    _load_active_merchant_rules,
    _load_category_suggestions,
    _rule_for_text,
    _suggest_category_id,
    _suggest_user_id,
)

router = APIRouter(prefix="/expense-syncs", tags=["Expense Syncs"])


def _default_external_account_id(provider: str, institution_name: str, account_name: str, account_mask: Optional[str]) -> str:
    base = f"{provider}|{institution_name}|{account_name}|{account_mask or ''}".lower()
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:32]


async def _load_connection(db: AsyncSession, family_id: int, connection_id: int, current_user: User) -> ExpenseSyncConnection:
    connection = await db.scalar(
        select(ExpenseSyncConnection).where(
            ExpenseSyncConnection.id == connection_id,
            ExpenseSyncConnection.family_id == family_id,
            ExpenseSyncConnection.status != "deleted",
        )
    )
    if not connection or (connection.owner_user_id != current_user.id and current_user.role not in {"admin", "super_admin"}):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="同步账户不存在")
    return connection


def _scoped_external_id(connection: ExpenseSyncConnection, tx: ExpenseSyncTransactionInput) -> Optional[str]:
    return f"{connection.provider}:{connection.external_account_id}:{tx.external_id}" if tx.external_id else None


@router.get("/providers", response_model=SuccessResponse[list[dict]])
async def list_sync_providers(current_user: User = Depends(get_current_user)):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    return SuccessResponse(data=list_expense_sync_providers(), message="获取成功")


@router.post("/plaid/link-token", response_model=SuccessResponse[PlaidLinkTokenResponse])
async def create_plaid_link_token(current_user: User = Depends(get_current_user)):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    try:
        token = await get_plaid_provider().create_link_token(current_user.id)
    except ExpenseSyncProviderNotConfigured as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ExpenseSyncProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SuccessResponse(data=PlaidLinkTokenResponse(link_token=token), message="Plaid Link token created")


@router.post("/plaid/exchange", response_model=SuccessResponse[PlaidExchangeResponse])
async def exchange_plaid_public_token(
    payload: PlaidExchangeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    try:
        plaid = get_plaid_provider()
        access_token, item_id = await plaid.exchange_public_token(payload.public_token)
        accounts = await plaid.get_accounts(access_token)
    except ExpenseSyncProviderNotConfigured as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ExpenseSyncProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    connections: list[ExpenseSyncConnection] = []
    for account in accounts:
        account_id = account.get("account_id")
        if not account_id:
            continue
        account_type = account.get("type") or "account"
        if account_type not in {"depository", "credit"}:
            continue
        existing = await db.scalar(
            select(ExpenseSyncConnection).where(
                ExpenseSyncConnection.family_id == current_user.family_id,
                ExpenseSyncConnection.owner_user_id == current_user.id,
                ExpenseSyncConnection.provider == "plaid",
                ExpenseSyncConnection.external_account_id == account_id,
            )
        )
        mask = account.get("mask")
        name = account.get("name") or account.get("official_name") or "Plaid Account"
        institution_name = str(payload.institution_name or account.get("institution_name") or "Plaid")
        if existing:
            existing.status = "active"
            existing.institution_name = institution_name
            existing.account_name = name[:120]
            existing.account_mask = str(mask)[:10] if mask else None
            existing.access_token = access_token
            existing.provider_item_id = item_id
            existing.configured_by = current_user.id
            existing.setup_source = "plaid_link"
            existing.sync_start_date = payload.sync_start_date
            existing.sync_cursor = None
            existing.updated_at = datetime.utcnow()
            connections.append(existing)
        else:
            connection = ExpenseSyncConnection(
                family_id=current_user.family_id,
                created_by=current_user.id,
                owner_user_id=current_user.id,
                configured_by=current_user.id,
                setup_source="plaid_link",
                provider="plaid",
                institution_name=institution_name,
                account_name=name[:120],
                account_mask=str(mask)[:10] if mask else None,
                external_account_id=account_id,
                access_token=access_token,
                provider_item_id=item_id,
                sync_start_date=payload.sync_start_date,
                status="active",
            )
            db.add(connection)
            connections.append(connection)
    if not connections:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plaid 没有返回可同步的银行/信用卡账户")
    await db.flush()
    return SuccessResponse(
        data=PlaidExchangeResponse(connections=[ExpenseSyncConnectionResponse.model_validate(item) for item in connections]),
        message="Plaid 账户已连接",
    )


@router.get("/connections", response_model=SuccessResponse[list[ExpenseSyncConnectionResponse]])
async def list_sync_connections(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    result = await db.execute(
        select(ExpenseSyncConnection)
        .where(
            ExpenseSyncConnection.family_id == current_user.family_id,
            ExpenseSyncConnection.owner_user_id == current_user.id,
            ExpenseSyncConnection.status != "deleted",
        )
        .order_by(ExpenseSyncConnection.created_at.desc())
    )
    return SuccessResponse(data=[ExpenseSyncConnectionResponse.model_validate(item) for item in result.scalars().all()], message="获取成功")


@router.post("/connections", response_model=SuccessResponse[ExpenseSyncConnectionResponse], status_code=status.HTTP_201_CREATED)
async def create_sync_connection(
    payload: ExpenseSyncConnectionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")

    provider = (payload.provider or "manual").strip().lower()[:30]
    external_account_id = payload.external_account_id or hashlib.sha256(
        f"{current_user.id}|{provider}|{payload.institution_name}|{payload.account_name}|{payload.account_mask or ''}".lower().encode("utf-8")
    ).hexdigest()[:32]
    existing = await db.scalar(
        select(ExpenseSyncConnection).where(
            ExpenseSyncConnection.family_id == current_user.family_id,
            ExpenseSyncConnection.owner_user_id == current_user.id,
            ExpenseSyncConnection.provider == provider,
            ExpenseSyncConnection.external_account_id == external_account_id,
        )
    )
    if existing:
        existing.status = "active"
        existing.institution_name = payload.institution_name
        existing.account_name = payload.account_name
        existing.account_mask = payload.account_mask
        existing.sync_start_date = payload.sync_start_date
        existing.updated_at = datetime.utcnow()
        await db.flush()
        return SuccessResponse(data=ExpenseSyncConnectionResponse.model_validate(existing), message="同步账户已存在，已重新启用")

    connection = ExpenseSyncConnection(
        family_id=current_user.family_id,
        created_by=current_user.id,
        owner_user_id=current_user.id,
        configured_by=current_user.id,
        setup_source="self",
        provider=provider,
        institution_name=payload.institution_name,
        account_name=payload.account_name,
        account_mask=payload.account_mask,
        external_account_id=external_account_id,
        sync_start_date=payload.sync_start_date,
        status="active",
    )
    db.add(connection)
    await db.flush()
    return SuccessResponse(data=ExpenseSyncConnectionResponse.model_validate(connection), message="同步账户已创建")


@router.patch("/connections/{connection_id}", response_model=SuccessResponse[ExpenseSyncConnectionResponse])
async def update_sync_connection(
    connection_id: int,
    payload: ExpenseSyncConnectionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    connection = await _load_connection(db, current_user.family_id, connection_id, current_user)
    if payload.status:
        connection.status = payload.status
    if payload.account_name is not None:
        connection.account_name = payload.account_name.strip()[:120]
    if "sync_start_date" in payload.model_fields_set:
        connection.sync_start_date = payload.sync_start_date
        connection.sync_cursor = None
    connection.updated_at = datetime.utcnow()
    await db.flush()
    return SuccessResponse(data=ExpenseSyncConnectionResponse.model_validate(connection), message="同步账户已更新")


@router.delete("/connections/{connection_id}", response_model=SuccessResponse[ExpenseSyncConnectionResponse])
async def disable_sync_connection(
    connection_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Soft-delete a sync connection without deleting audit history."""
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    connection = await _load_connection(db, current_user.family_id, connection_id, current_user)
    connection.status = "deleted"
    connection.updated_at = datetime.utcnow()
    await db.flush()
    return SuccessResponse(data=ExpenseSyncConnectionResponse.model_validate(connection), message="同步账户已删除")


@router.get("/connections/{connection_id}/logs", response_model=SuccessResponse[list[ExpenseSyncLogResponse]])
async def list_sync_logs(
    connection_id: int,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    await _load_connection(db, current_user.family_id, connection_id, current_user)
    result = await db.execute(
        select(ExpenseSyncLog)
        .where(ExpenseSyncLog.family_id == current_user.family_id, ExpenseSyncLog.connection_id == connection_id)
        .order_by(ExpenseSyncLog.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    return SuccessResponse(data=[ExpenseSyncLogResponse.model_validate(item) for item in result.scalars().all()], message="获取成功")


@router.post("/connections/{connection_id}/sync", response_model=SuccessResponse[ExpenseSyncRunResponse])
async def run_sync_connection(
    connection_id: int,
    payload: ExpenseSyncRunRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")

    connection = await _load_connection(db, current_user.family_id, connection_id, current_user)
    if connection.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="同步账户未启用")

    log = ExpenseSyncLog(
        family_id=current_user.family_id,
        connection_id=connection.id,
        provider=connection.provider,
        status="running",
        started_at=datetime.utcnow(),
    )
    db.add(log)
    await db.flush()

    try:
        provider = get_expense_sync_provider(connection.provider)
        transactions = payload.transactions if payload.transactions is not None else await provider.fetch_transactions(connection)
        if not transactions:
            log.status = "success"
            log.finished_at = datetime.utcnow()
            log.message = "没有可同步的交易"
            sync_finished_at = datetime.utcnow()
            connection.last_sync_at = sync_finished_at
            connection.sync_start_date = sync_finished_at.date() - timedelta(days=1)
            connection.last_error = None
            connection.updated_at = sync_finished_at
            await db.flush()
            return SuccessResponse(
                data=ExpenseSyncRunResponse(
                    connection=ExpenseSyncConnectionResponse.model_validate(connection),
                    batch=None,
                    log=ExpenseSyncLogResponse.model_validate(log),
                ),
                message="没有可同步的交易",
            )

        by_category_name, fallback_category_id, all_categories = await _load_category_suggestions(db, current_user.family_id)
        members_result = await db.execute(select(User).where(User.family_id == current_user.family_id))
        members = members_result.scalars().all()
        merchant_rules = await _load_active_merchant_rules(db, current_user.family_id)
        accounting_ai = AccountingAiService()

        seen_fingerprints: set[str] = set()
        rows_to_create: list[dict] = []
        duplicate_rows = error_rows = 0

        if connection.sync_start_date:
            transactions = [tx for tx in transactions if tx.transaction_date >= connection.sync_start_date]

        for idx, tx in enumerate(transactions, start=1):
            description = tx.description or tx.merchant or "同步交易"
            merchant = tx.merchant or tx.description or "同步交易"
            display_text = " ".join(v for v in [merchant, description, tx.provider_category] if v)
            scoped_external_id = _scoped_external_id(connection, tx)
            fingerprint = _fingerprint(tx.transaction_date, tx.amount, tx.currency_code, display_text, scoped_external_id)
            duplicate_status = "none"
            duplicate_expense_id = None
            error: Optional[str] = None

            if not tx.transaction_date:
                error = "缺少交易日期"
            elif tx.amount <= 0:
                error = "缺少或无法识别支出金额"

            if fingerprint and fingerprint in seen_fingerprints:
                duplicate_status = "in_batch"
            elif error is None:
                existing_row = await db.scalar(
                    select(exists().where(
                        ExpenseImportRow.fingerprint == fingerprint,
                        ExpenseImportRow.batch_id == ExpenseImportBatch.id,
                        ExpenseImportBatch.family_id == current_user.family_id,
                    ))
                ) if fingerprint else False
                if existing_row:
                    duplicate_status = "existing"
                else:
                    duplicate_expense_id = await _existing_duplicate_id(db, current_user.family_id, tx.transaction_date, tx.amount, display_text)
                    if duplicate_expense_id:
                        duplicate_status = "existing"
            if fingerprint:
                seen_fingerprints.add(fingerprint)

            if duplicate_status != "none":
                duplicate_rows += 1
                continue

            row_status = "error" if error else "pending"
            if error:
                error_rows += 1

            matched_rule: Optional[ExpenseMerchantRule] = _rule_for_text(display_text, merchant_rules)
            suggested_category_id = matched_rule.category_id if matched_rule else _suggest_category_id(display_text, by_category_name, fallback_category_id, tx.provider_category)
            suggested_user_id = matched_rule.user_id if matched_rule and matched_rule.user_id else _suggest_user_id(display_text, members)
            suggestion_source = "merchant_rule" if matched_rule else ("provider" if tx.provider_category else "keyword")
            suggestion_confidence = 0.95 if matched_rule else (0.72 if tx.provider_category else 0.60)
            if error is None and not matched_rule and accounting_ai.is_configured:
                ai_suggestion = await accounting_ai.suggest_category(
                    merchant=merchant,
                    description=description,
                    provider_category=tx.provider_category,
                    categories=all_categories,
                )
                if ai_suggestion and ai_suggestion.category_id:
                    suggested_category_id = ai_suggestion.category_id
                    suggestion_confidence = max(suggestion_confidence, ai_suggestion.confidence)
                    suggestion_source = "ai"

            rows_to_create.append({
                "row_index": idx,
                "status": row_status,
                "transaction_date": tx.transaction_date,
                "amount": round(float(tx.amount), 2),
                "currency_code": tx.currency_code.upper(),
                "description": description[:255],
                "merchant": merchant[:255],
                "external_id": tx.external_id,
                "fingerprint": fingerprint,
                "suggested_category_id": suggested_category_id,
                "suggested_user_id": suggested_user_id,
                "suggestion_source": suggestion_source,
                "suggestion_confidence": suggestion_confidence,
                "needs_review": True,
                "duplicate_status": "none",
                "duplicate_expense_id": duplicate_expense_id,
                "error_message": error,
                "raw_data": {
                    "source": "sync",
                    "provider": connection.provider,
                    "institution_name": connection.institution_name,
                    "account_name": connection.account_name,
                    "provider_category": tx.provider_category,
                    "external_id": tx.external_id,
                },
            })

        batch = None
        hydrated_batch = None
        if rows_to_create:
            batch = ExpenseImportBatch(
                family_id=current_user.family_id,
                created_by=current_user.id,
                source=f"sync:{connection.provider}"[:30],
                filename=f"{connection.institution_name} {connection.account_name}".strip()[:255],
                file_type="sync",
                status="pending",
                total_rows=len(rows_to_create),
                valid_rows=sum(1 for row in rows_to_create if row["status"] == "pending"),
                duplicate_rows=0,
                error_rows=sum(1 for row in rows_to_create if row["status"] == "error"),
            )
            db.add(batch)
            await db.flush()
            for row_data in rows_to_create:
                db.add(ExpenseImportRow(batch_id=batch.id, **row_data))
            await db.flush()
            result = await db.execute(
                select(ExpenseImportBatch).options(selectinload(ExpenseImportBatch.rows)).where(ExpenseImportBatch.id == batch.id)
            )
            hydrated_batch = result.scalar_one()
            log.batch_id = batch.id

        log.status = "success"
        log.finished_at = datetime.utcnow()
        log.fetched_count = len(transactions)
        log.created_count = len(rows_to_create)
        log.duplicate_count = duplicate_rows
        log.error_count = error_rows
        log.message = "同步完成" if rows_to_create else "没有新的可导入交易"
        sync_finished_at = datetime.utcnow()
        connection.last_sync_at = sync_finished_at
        connection.sync_start_date = sync_finished_at.date() - timedelta(days=1)
        connection.last_error = None
        connection.updated_at = sync_finished_at
        await db.flush()

        return SuccessResponse(
            data=ExpenseSyncRunResponse(
                connection=ExpenseSyncConnectionResponse.model_validate(connection),
                batch=_batch_response(hydrated_batch) if hydrated_batch else None,
                log=ExpenseSyncLogResponse.model_validate(log),
            ),
            message="同步完成，请在待确认账单中审核入账" if hydrated_batch else "没有新的可导入交易",
        )
    except ExpenseSyncProviderNotConfigured as exc:
        log.status = "failed"
        log.finished_at = datetime.utcnow()
        log.message = str(exc)[:255]
        connection.last_error = str(exc)[:255]
        connection.updated_at = datetime.utcnow()
        await db.flush()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ExpenseSyncProviderError as exc:
        log.status = "failed"
        log.finished_at = datetime.utcnow()
        log.message = str(exc)[:255]
        connection.last_error = str(exc)[:255]
        connection.updated_at = datetime.utcnow()
        await db.flush()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        log.status = "failed"
        log.finished_at = datetime.utcnow()
        log.message = str(exc)[:255]
        connection.last_error = str(exc)[:255]
        connection.updated_at = datetime.utcnow()
        await db.flush()
        raise
