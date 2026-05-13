"""Expense bill import center routes.

Stage 1 focuses on file-based imports: CSV/XLSX/OFX/QFX -> parsed pending rows ->
user review -> confirmed expenses. It intentionally does not auto-post records without a
confirmation request.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.currency import Currency
from app.models.expense import Expense, ExpenseCategory, ExpenseImportBatch, ExpenseImportRow, ExpenseMerchantRule, ExpenseSplit, ExpenseSyncLog
from app.models.user import User
from app.schemas.common import SuccessResponse
from app.schemas.expense import (
    ExpenseImportBatchResponse,
    ExpenseImportConfirmRequest,
    ExpenseImportConfirmResponse,
    ExpenseImportRowResponse,
    ExpenseImportPendingResponse,
    ExpenseImportSmartReviewItem,
    ExpenseImportSmartReviewResponse,
    ExpenseImportMerchantGroup,
    ExpenseMerchantRuleResponse,
    ExpenseMerchantRuleUpdate,
)
from app.services.accounting_ai_service import AccountingAiService
from app.services.level_service import rebuild_expense_diamond_spends, delete_expense_diamond_spends
from app.services.split_allocation_service import sync_split_only_allocations, delete_split_only_allocations
from app.utils.cache import invalidate_family_expense_cache
from app.utils.security import get_current_user
from app.utils.seed_data import seed_expense_categories

router = APIRouter(prefix="/expense-imports", tags=["Expense Imports"])

MAX_IMPORT_BYTES = 10 * 1024 * 1024
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".ofx", ".qfx"}
DEFAULT_SOURCE = "auto"

DATE_HEADERS = {
    "date", "transaction date", "posted date", "post date", "clearing date", "time", "datetime",
    "交易时间", "交易日期", "交易创建时间", "付款时间", "记账日期", "账单时间", "支付时间",
    "入账日期", "发生时间", "trans date", "dtposted",
}
AMOUNT_HEADERS = {
    "amount", "amount (usd)", "amount（usd）", "金额", "金额(元)", "金额（元）", "交易金额",
    "支出", "消费", "debit", "paid out", "trnamt", "amt",
}
EXPENSE_HEADERS = {"支出", "支出金额", "消费", "debit", "paid out", "withdrawal"}
INCOME_HEADERS = {"收入", "收入金额", "credit", "paid in", "deposit"}
DESCRIPTION_HEADERS = {
    "description", "memo", "备注", "商品", "商品说明", "交易说明", "交易备注", "摘要", "name",
    "payee", "merchant", "商户", "交易对方", "对方", "收款方", "付款说明", "交易分类",
}
MERCHANT_HEADERS = {"merchant", "商户", "交易对方", "对方", "收款方", "name", "payee", "description"}
CATEGORY_HEADERS = {"category", "交易分类", "分类"}
ID_HEADERS = {"id", "transaction id", "fitid", "交易号", "交易单号", "交易订单号", "商户单号", "商家订单号", "账单号", "流水号", "订单号"}
CURRENCY_HEADERS = {"currency", "币种", "货币", "currency code"}
TYPE_HEADERS = {"type", "交易类型", "收支", "收/支", "方向"}
STATUS_HEADERS = {"状态", "当前状态", "交易状态", "status"}

CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("交通", ("地铁", "公交", "uber", "lyft", "taxi", "滴滴", "高德", "停车", "加油", "train", "mta")),
    ("奶茶小吃", ("咖啡", "奶茶", "starbucks", "星巴克", "喜茶", "茶", "甜品", "面包", "snack")),
    ("外食", ("餐", "饭", "restaurant", "doordash", "ubereats", "麦当劳", "肯德基", "kfc", "外卖")),
    ("伙食", ("超市", "grocery", "whole foods", "trader joe", "costco", "菜", "食品")),
    ("日用品", ("target", "cvs", "walgreens", "日用品", "药妆", "卫生纸")),
    ("医疗", ("医院", "药", "clinic", "pharmacy", "doctor", "medical")),
    ("购物", ("amazon", "淘宝", "天猫", "京东", "拼多多", "购物", "mall", "store")),
    ("订阅服务", ("netflix", "spotify", "icloud", "openai", "subscription", "会员", "订阅")),
    ("娱乐", ("电影", "游戏", "steam", "影院", "ticket", "amc", "娱乐")),
    ("旅游", ("hotel", "airbnb", "flight", "机票", "酒店", "旅行", "旅游")),
]


def _clean_header(value: Any) -> str:
    return str(value or "").strip().replace("\ufeff", "").lower()


def _first_value(row: dict[str, Any], headers: set[str]) -> Optional[str]:
    for key, value in row.items():
        normalized = _clean_header(key)
        compact = re.sub(r"[\s_（）()/-]+", "", normalized)
        if (
            normalized in headers
            or compact in {re.sub(r"[\s_（）()/-]+", "", h.lower()) for h in headers}
            or any(h in normalized for h in headers if len(h) >= 3)
            or any(re.sub(r"[\s_（）()/-]+", "", h.lower()) in compact for h in headers if len(h) >= 3)
        ):
            if value is not None and str(value).strip() != "":
                return str(value).strip()
    return None


def _normalize_text(value: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).lower()


def _parse_date(value: Any) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip().replace("年", "-").replace("月", "-").replace("日", "")
    text = re.sub(r"[./]", "-", text)
    if re.match(r"^\d{8}", text):
        text = f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    # OFX date format: 20260509120000[-5:EST]
    if re.match(r"^\d{14}", text):
        text = f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%m-%d-%Y", "%m-%d-%y", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        amount = float(value)
    else:
        text = str(value).strip()
        text = text.replace(",", "").replace("￥", "").replace("¥", "").replace("$", "")
        text = text.replace("USD", "").replace("CNY", "").replace("RMB", "").replace("元", "")
        if text.startswith("(") and text.endswith(")"):
            text = f"-{text[1:-1]}"
        text = re.sub(r"[^0-9.\-]", "", text)
        if text in {"", "-", "."}:
            return None
        try:
            amount = float(text)
        except ValueError:
            return None
    if amount == 0:
        return None
    return round(abs(amount), 2)


def _guess_currency(row: dict[str, Any], source: str) -> str:
    raw = " ".join([_first_value(row, CURRENCY_HEADERS) or "", *[str(key) for key in row.keys()]]).upper()
    if "USD" in raw or "$" in raw:
        return "USD"
    if "HKD" in raw:
        return "HKD"
    if "JPY" in raw:
        return "JPY"
    if "CAD" in raw:
        return "CAD"
    if "CNY" in raw or "RMB" in raw or "人民币" in raw or "¥" in raw or "￥" in raw:
        return "CNY"
    return "USD" if source in {"chase", "amex", "citi", "apple_card", "bank"} else "CNY"


def _looks_like_income(row: dict[str, Any]) -> bool:
    row_type = (_first_value(row, TYPE_HEADERS) or "").lower()
    status_text = (_first_value(row, STATUS_HEADERS) or "").lower()
    if any(word in status_text for word in ("退款", "已退款", "refund", "reversed", "declined", "失败", "关闭")):
        return True
    if any(word in row_type for word in ("支出", "消费", "debit", "sale", "purchase", "withdrawal")):
        return False
    if any(word in row_type for word in ("收入", "入账", "credit", "deposit", "income", "payment", "refund", "return", "退款", "还款")):
        return True
    if _first_value(row, INCOME_HEADERS) and not _first_value(row, EXPENSE_HEADERS):
        return True
    raw_amount = _first_value(row, AMOUNT_HEADERS)
    if raw_amount and str(raw_amount).strip().startswith("+"):
        return True
    return False


def _extract_amount(row: dict[str, Any]) -> Optional[float]:
    expense_value = _first_value(row, EXPENSE_HEADERS)
    if expense_value:
        return _parse_amount(expense_value)
    amount_value = _first_value(row, AMOUNT_HEADERS)
    return _parse_amount(amount_value)


def _fingerprint(tx_date: Optional[date], amount: Optional[float], currency_code: str, description: Optional[str], external_id: Optional[str]) -> Optional[str]:
    if external_id:
        base = f"id:{external_id.strip().lower()}"
    elif tx_date and amount is not None:
        base = f"{tx_date.isoformat()}|{amount:.2f}|{currency_code.upper()}|{_normalize_text(description)[:80]}"
    else:
        return None
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def _merchant_key(value: Optional[str]) -> str:
    text = _normalize_text(value)
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:160]


async def _load_active_merchant_rules(db: AsyncSession, family_id: int) -> dict[str, ExpenseMerchantRule]:
    result = await db.execute(
        select(ExpenseMerchantRule).where(
            ExpenseMerchantRule.family_id == family_id,
            ExpenseMerchantRule.is_active == True,
        )
    )
    return {rule.merchant_key: rule for rule in result.scalars().all() if rule.merchant_key}


def _rule_for_text(text: str, rules: dict[str, ExpenseMerchantRule]) -> Optional[ExpenseMerchantRule]:
    key = _merchant_key(text)
    if not key:
        return None
    if key in rules:
        return rules[key]
    for merchant_key, rule in rules.items():
        if len(merchant_key) >= 3 and (merchant_key in key or key in merchant_key):
            return rule
    return None


async def _load_active_ignore_rules(db: AsyncSession, family_id: int) -> dict[str, ExpenseImportIgnoreRule]:
    result = await db.execute(
        select(ExpenseImportIgnoreRule).where(
            ExpenseImportIgnoreRule.family_id == family_id,
            ExpenseImportIgnoreRule.is_active == True,
        )
    )
    return {rule.merchant_key: rule for rule in result.scalars().all() if rule.merchant_key}


def _ignore_rule_for_text(text: str, rules: dict[str, ExpenseImportIgnoreRule]) -> Optional[ExpenseImportIgnoreRule]:
    key = _merchant_key(text)
    if not key:
        return None
    if key in rules:
        return rules[key]
    for merchant_key, rule in rules.items():
        if len(merchant_key) >= 3 and (merchant_key in key or key in merchant_key):
            return rule
    return None


async def _learn_ignore_rule(
    db: AsyncSession,
    *,
    family_id: int,
    merchant: Optional[str],
    description: Optional[str],
    created_by: int,
    reason: Optional[str] = None,
) -> Optional[ExpenseImportIgnoreRule]:
    display = (merchant or description or "").strip()[:255]
    key = _merchant_key(display)
    if not key:
        return None
    rule = await db.scalar(
        select(ExpenseImportIgnoreRule).where(
            ExpenseImportIgnoreRule.family_id == family_id,
            ExpenseImportIgnoreRule.merchant_key == key,
        )
    )
    if rule:
        rule.display_merchant = display or rule.display_merchant
        rule.reason = reason or rule.reason
        rule.is_active = True
        rule.match_count = int(rule.match_count or 0) + 1
        rule.updated_at = datetime.utcnow()
        return rule
    rule = ExpenseImportIgnoreRule(
        family_id=family_id,
        merchant_key=key,
        display_merchant=display or key,
        reason=reason,
        is_active=True,
        match_count=1,
        created_by=created_by,
    )
    db.add(rule)
    return rule


async def _learn_merchant_rule(
    db: AsyncSession,
    *,
    family_id: int,
    merchant: Optional[str],
    description: Optional[str],
    category_id: int,
    user_id: int,
    created_by: int,
) -> None:
    display = (merchant or description or "").strip()[:255]
    key = _merchant_key(display)
    if not key:
        return
    rule = await db.scalar(
        select(ExpenseMerchantRule).where(
            ExpenseMerchantRule.family_id == family_id,
            ExpenseMerchantRule.merchant_key == key,
        )
    )
    if rule:
        rule.display_merchant = display or rule.display_merchant
        rule.category_id = category_id
        rule.user_id = user_id
        rule.is_active = True
        rule.confidence = 0.95
        rule.match_count = int(rule.match_count or 0) + 1
        rule.updated_at = datetime.utcnow()
        return
    db.add(ExpenseMerchantRule(
        family_id=family_id,
        merchant_key=key,
        display_merchant=display or key,
        category_id=category_id,
        user_id=user_id,
        is_active=True,
        confidence=0.95,
        match_count=1,
        created_by=created_by,
    ))


def _csv_dict_rows(content: bytes) -> list[dict[str, Any]]:
    for encoding in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = content.decode("utf-8", errors="replace")

    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return []

    # WeChat/Alipay exports often have explanatory preamble lines before the real header.
    header_index = 0
    for idx, line in enumerate(lines[:30]):
        lowered = line.lower()
        if any(h in lowered for h in ("交易时间", "交易日期", "transaction", "date")) and any(
            h in lowered for h in ("金额", "amount", "支出", "收入")
        ):
            header_index = idx
            break

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_index:])))
    return [dict(row) for row in reader]


def _xlsx_dict_rows(content: bytes) -> list[dict[str, Any]]:
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    header_index = 0
    for idx, values in enumerate(rows[:30]):
        joined = " ".join(str(v or "") for v in values).lower()
        if any(h in joined for h in ("交易时间", "交易日期", "transaction", "date")) and any(
            h in joined for h in ("金额", "amount", "支出", "收入")
        ):
            header_index = idx
            break
    headers = [str(v or "").strip() for v in rows[header_index]]
    result: list[dict[str, Any]] = []
    for values in rows[header_index + 1 :]:
        if not any(v not in (None, "") for v in values):
            continue
        result.append({headers[i] if i < len(headers) else f"col_{i}": values[i] if i < len(values) else None for i in range(len(headers))})
    return result


def _ofx_tag(block: str, tag: str) -> Optional[str]:
    match = re.search(rf"<{tag}>([^<\r\n]+)", block, re.IGNORECASE)
    return match.group(1).strip() if match else None


def _ofx_dict_rows(content: bytes) -> list[dict[str, Any]]:
    text = content.decode("utf-8", errors="replace")
    blocks = re.findall(r"<STMTTRN>(.*?)(?=<STMTTRN>|</BANKTRANLIST>|$)", text, flags=re.IGNORECASE | re.DOTALL)
    rows: list[dict[str, Any]] = []
    for block in blocks:
        rows.append({
            "dtposted": _ofx_tag(block, "DTPOSTED"),
            "trnamt": _ofx_tag(block, "TRNAMT"),
            "name": _ofx_tag(block, "NAME"),
            "memo": _ofx_tag(block, "MEMO"),
            "fitid": _ofx_tag(block, "FITID"),
            "type": _ofx_tag(block, "TRNTYPE"),
        })
    return rows


def _parse_rows(content: bytes, filename: str) -> tuple[str, list[dict[str, Any]]]:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="仅支持 CSV、XLSX、OFX、QFX 文件")
    if suffix == ".csv":
        return "csv", _csv_dict_rows(content)
    if suffix == ".xlsx":
        return "xlsx", _xlsx_dict_rows(content)
    return suffix.lstrip("."), _ofx_dict_rows(content)


def _suggest_source(filename: str, source: str) -> str:
    if source and source != DEFAULT_SOURCE:
        return source
    name = (filename or "").lower()
    if "wechat" in name or "微信" in name:
        return "wechat"
    if "alipay" in name or "支付宝" in name:
        return "alipay"
    if "apple" in name:
        return "apple_card"
    if "chase" in name:
        return "chase"
    if "amex" in name or "american express" in name:
        return "amex"
    if "citi" in name:
        return "citi"
    return "bank"


async def _load_category_suggestions(db: AsyncSession, family_id: int) -> tuple[dict[str, int], Optional[int], list[ExpenseCategory]]:
    await seed_expense_categories(db, family_id)
    result = await db.execute(select(ExpenseCategory).where(ExpenseCategory.family_id == family_id))
    categories = result.scalars().all()
    by_name = {c.name: c.id for c in categories}
    fallback = by_name.get("其他") or (categories[0].id if categories else None)
    return by_name, fallback, categories


def _suggest_category_id(text: str, by_name: dict[str, int], fallback: Optional[int], provider_category: Optional[str] = None) -> Optional[int]:
    provider_text = (provider_category or "").strip()
    if provider_text:
        for name, category_id in by_name.items():
            if name == provider_text or name in provider_text or provider_text in name:
                return category_id
    lowered = f"{provider_text} {text}".lower()
    for category_name, keywords in CATEGORY_KEYWORDS:
        if category_name in by_name and any(keyword.lower() in lowered for keyword in keywords):
            return by_name[category_name]
    return fallback


def _suggest_user_id(text: str, members: Iterable[User]) -> Optional[int]:
    lowered = text.lower()
    for member in members:
        if member.username and member.username.lower() in lowered:
            return member.id
    return None


async def _existing_duplicate_id(
    db: AsyncSession,
    family_id: int,
    tx_date: Optional[date],
    amount: Optional[float],
    description: Optional[str],
) -> Optional[int]:
    if not tx_date or amount is None:
        return None
    result = await db.execute(
        select(Expense).where(
            Expense.family_id == family_id,
            Expense.expense_date == tx_date,
            Expense.amount == amount,
            Expense.allocation_source_id.is_(None),
        ).limit(20)
    )
    target = _normalize_text(description)
    for expense in result.scalars().all():
        existing = _normalize_text(expense.description)
        if target and (target == existing or target in existing or existing in target):
            return expense.id
    return None


def _batch_current_counts(batch: ExpenseImportBatch) -> tuple[int, int, int, int, int]:
    rows = list(batch.rows or [])
    if not rows:
        return batch.valid_rows, batch.duplicate_rows, batch.error_rows, batch.imported_rows, 0
    pending_rows = [row for row in rows if row.status == "pending"]
    ready_count = len([row for row in pending_rows if row.duplicate_status == "none" and not row.error_message])
    duplicate_count = len([row for row in pending_rows if row.duplicate_status != "none"])
    error_count = len([row for row in rows if row.status == "error" or (row.status == "pending" and row.error_message)])
    imported_count = len([row for row in rows if row.status == "imported"])
    ignored_count = len([row for row in rows if row.status in {"ignored", "skipped"}])
    return ready_count, duplicate_count, error_count, imported_count, ignored_count


async def _refresh_batch_progress(db: AsyncSession, batch: ExpenseImportBatch) -> None:
    ready_count, duplicate_count, error_count, imported_count, ignored_count = _batch_current_counts(batch)
    unresolved_count = ready_count + duplicate_count + error_count
    batch.valid_rows = ready_count
    batch.duplicate_rows = duplicate_count
    batch.error_rows = error_count
    batch.imported_rows = imported_count
    if unresolved_count == 0:
        batch.status = "imported" if imported_count > 0 else "skipped"
        batch.imported_at = batch.imported_at or datetime.utcnow()
    elif imported_count > 0 or ignored_count > 0:
        batch.status = "partial"
    else:
        batch.status = "pending"
    await db.flush()


def _batch_summary_response(batch: ExpenseImportBatch) -> ExpenseImportBatchResponse:
    ready_count, duplicate_count, error_count, imported_count, _ignored_count = _batch_current_counts(batch)
    return ExpenseImportBatchResponse(
        id=batch.id,
        family_id=batch.family_id,
        created_by=batch.created_by,
        source=batch.source,
        filename=batch.filename,
        file_type=batch.file_type,
        status=batch.status,
        total_rows=batch.total_rows,
        valid_rows=ready_count,
        duplicate_rows=duplicate_count,
        error_rows=error_count,
        imported_rows=imported_count,
        created_at=batch.created_at,
        imported_at=batch.imported_at,
        rows=None,
    )


def _batch_response(batch: ExpenseImportBatch) -> ExpenseImportBatchResponse:
    data = _batch_summary_response(batch)
    data.rows = sorted(
        [ExpenseImportRowResponse.model_validate(row) for row in (batch.rows or [])],
        key=lambda r: r.row_index,
    )
    return data


@router.get("", response_model=SuccessResponse[list[ExpenseImportBatchResponse]])
async def list_import_batches(
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    result = await db.execute(
        select(ExpenseImportBatch)
        .options(selectinload(ExpenseImportBatch.rows))
        .where(ExpenseImportBatch.family_id == current_user.family_id)
        .order_by(ExpenseImportBatch.created_at.desc())
        .limit(limit)
    )
    return SuccessResponse(data=[_batch_summary_response(b) for b in result.scalars().all()], message="获取成功")


@router.get("/pending/review", response_model=SuccessResponse[ExpenseImportPendingResponse])
async def list_pending_review_rows(
    limit: int = Query(100, ge=1, le=300),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    result = await db.execute(
        select(ExpenseImportRow)
        .join(ExpenseImportBatch, ExpenseImportRow.batch_id == ExpenseImportBatch.id)
        .where(
            ExpenseImportBatch.family_id == current_user.family_id,
            ExpenseImportRow.status == "pending",
        )
        .order_by(ExpenseImportRow.created_at.desc(), ExpenseImportRow.row_index.asc())
        .limit(limit)
    )
    rows = result.scalars().all()
    batch_ids = sorted({row.batch_id for row in rows})
    batches: list[ExpenseImportBatch] = []
    if batch_ids:
        batch_result = await db.execute(
            select(ExpenseImportBatch)
            .options(selectinload(ExpenseImportBatch.rows))
            .where(ExpenseImportBatch.id.in_(batch_ids), ExpenseImportBatch.family_id == current_user.family_id)
            .order_by(ExpenseImportBatch.created_at.desc())
        )
        batches = list(batch_result.scalars().all())
    return SuccessResponse(
        data=ExpenseImportPendingResponse(
            batches=[_batch_summary_response(batch) for batch in batches],
            rows=[ExpenseImportRowResponse.model_validate(row) for row in rows],
        ),
        message="获取成功",
    )


@router.get("/merchant-rules", response_model=SuccessResponse[list[ExpenseMerchantRuleResponse]])
async def list_merchant_rules(
    include_disabled: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    query = select(ExpenseMerchantRule).where(ExpenseMerchantRule.family_id == current_user.family_id)
    if not include_disabled:
        query = query.where(ExpenseMerchantRule.is_active == True)
    query = query.order_by(ExpenseMerchantRule.updated_at.desc())
    result = await db.execute(query)
    return SuccessResponse(data=[ExpenseMerchantRuleResponse.model_validate(rule) for rule in result.scalars().all()], message="获取成功")


@router.patch("/merchant-rules/{rule_id}", response_model=SuccessResponse[ExpenseMerchantRuleResponse])
async def update_merchant_rule(
    rule_id: int,
    payload: ExpenseMerchantRuleUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    rule = await db.scalar(select(ExpenseMerchantRule).where(ExpenseMerchantRule.id == rule_id, ExpenseMerchantRule.family_id == current_user.family_id))
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="商户规则不存在")
    if payload.category_id is not None:
        category_exists = await db.scalar(select(exists().where(ExpenseCategory.id == payload.category_id, ExpenseCategory.family_id == current_user.family_id)))
        if not category_exists:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="分类不存在")
        rule.category_id = payload.category_id
    if payload.user_id is not None:
        user_exists = await db.scalar(select(exists().where(User.id == payload.user_id, User.family_id == current_user.family_id)))
        if not user_exists:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="付款人不存在")
        rule.user_id = payload.user_id
    if payload.is_active is not None:
        rule.is_active = payload.is_active
    rule.updated_at = datetime.utcnow()
    await db.flush()
    return SuccessResponse(data=ExpenseMerchantRuleResponse.model_validate(rule), message="规则已更新")


@router.get("/{batch_id}", response_model=SuccessResponse[ExpenseImportBatchResponse])
async def get_import_batch(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    result = await db.execute(
        select(ExpenseImportBatch)
        .options(selectinload(ExpenseImportBatch.rows))
        .where(ExpenseImportBatch.id == batch_id, ExpenseImportBatch.family_id == current_user.family_id)
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入批次不存在")
    return SuccessResponse(data=_batch_response(batch), message="获取成功")


@router.post("/{batch_id}/rollback", response_model=SuccessResponse[dict[str, int]])
async def rollback_import_batch(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Rollback expenses created by one import/sync batch.

    Only linked expenses from this batch are deleted. Manual expenses that happen
    to share date/amount/description are never touched.
    """
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")

    result = await db.execute(
        select(ExpenseImportBatch)
        .options(selectinload(ExpenseImportBatch.rows))
        .where(ExpenseImportBatch.id == batch_id, ExpenseImportBatch.family_id == current_user.family_id)
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入批次不存在")

    imported_rows = [row for row in (batch.rows or []) if row.status == "imported" and row.expense_id is not None]
    if not imported_rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该批次没有可撤销的入账记录")

    expense_ids = sorted({int(row.expense_id) for row in imported_rows if row.expense_id is not None})
    result = await db.execute(
        select(Expense).where(Expense.id.in_(expense_ids), Expense.family_id == current_user.family_id)
    )
    expenses = {int(expense.id): expense for expense in result.scalars().all()}

    deleted_expenses = 0
    for row in imported_rows:
        expense = expenses.get(int(row.expense_id)) if row.expense_id is not None else None
        if expense:
            if getattr(expense, "split_only", False):
                await delete_split_only_allocations(db, int(expense.id))
            await delete_expense_diamond_spends(db, int(expense.id))
            await db.delete(expense)
            deleted_expenses += 1
        row.status = "rolled_back"
        row.expense_id = None
        row.needs_review = False

    await db.flush()
    batch.imported_rows = await db.scalar(
        select(func.count()).select_from(ExpenseImportRow).where(
            ExpenseImportRow.batch_id == batch.id,
            ExpenseImportRow.status == "imported",
        )
    ) or 0
    batch.status = "rolled_back" if batch.imported_rows == 0 else "partial"
    if batch.imported_rows == 0:
        batch.imported_at = None
    await invalidate_family_expense_cache(current_user.family_id)

    return SuccessResponse(
        data={"batch_id": batch_id, "rolled_back_rows": len(imported_rows), "deleted_expenses": deleted_expenses},
        message="本批次入账已撤销",
    )


@router.delete("/{batch_id}", response_model=SuccessResponse[dict[str, int]])
async def delete_import_batch(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete an unconfirmed import/sync batch and its parsed rows.

    This intentionally refuses to remove batches that already created real
    expenses. Use the expense deletion flow for posted ledger records so stats,
    splits, and diamond spends remain consistent.
    """
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")

    result = await db.execute(
        select(ExpenseImportBatch)
        .options(selectinload(ExpenseImportBatch.rows))
        .where(ExpenseImportBatch.id == batch_id, ExpenseImportBatch.family_id == current_user.family_id)
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入批次不存在")

    posted_rows = [row for row in (batch.rows or []) if row.status == "imported" or row.expense_id is not None]
    if posted_rows or batch.imported_rows > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该批次已有正式入账记录，不能直接删除导入记录；如需撤销，请先在支出列表删除对应支出。",
        )

    deleted_rows = len(batch.rows or [])
    log_result = await db.execute(
        select(ExpenseSyncLog).where(
            ExpenseSyncLog.family_id == current_user.family_id,
            ExpenseSyncLog.batch_id == batch_id,
        )
    )
    for log in log_result.scalars().all():
        log.batch_id = None
    await db.delete(batch)
    await db.flush()
    return SuccessResponse(data={"deleted_batch_id": batch_id, "deleted_rows": deleted_rows}, message="导入记录已删除")


@router.post("/upload", response_model=SuccessResponse[ExpenseImportBatchResponse])
async def upload_import_file(
    file: UploadFile = File(...),
    source: str = Form(DEFAULT_SOURCE),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")

    content = await file.read()
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件不能超过 10MB")

    detected_source = _suggest_source(file.filename or "", source)
    file_type, parsed_rows = _parse_rows(content, file.filename or "statement.csv")
    if not parsed_rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="没有识别到账单明细")

    by_category_name, fallback_category_id, all_categories = await _load_category_suggestions(db, current_user.family_id)
    members_result = await db.execute(select(User).where(User.family_id == current_user.family_id))
    members = members_result.scalars().all()
    merchant_rules = await _load_active_merchant_rules(db, current_user.family_id)
    accounting_ai = AccountingAiService()

    batch = ExpenseImportBatch(
        family_id=current_user.family_id,
        created_by=current_user.id,
        source=detected_source,
        filename=file.filename,
        file_type=file_type,
        status="pending",
    )
    db.add(batch)
    await db.flush()

    seen_fingerprints: set[str] = set()
    valid_rows = duplicate_rows = error_rows = 0

    for idx, raw_row in enumerate(parsed_rows, start=1):
        tx_date = _parse_date(_first_value(raw_row, DATE_HEADERS))
        description = _first_value(raw_row, DESCRIPTION_HEADERS)
        merchant = _first_value(raw_row, {"merchant", "商户", "交易对方", "name", "payee"}) or description
        external_id = _first_value(raw_row, ID_HEADERS)
        currency_code = _guess_currency(raw_row, detected_source)
        amount = _extract_amount(raw_row)
        error: Optional[str] = None

        if _looks_like_income(raw_row):
            error = "收入/退款记录暂不导入支出"
        elif not tx_date:
            error = "缺少或无法识别交易日期"
        elif amount is None:
            error = "缺少或无法识别支出金额"
        elif not description and not merchant:
            error = "缺少交易说明"

        provider_category = _first_value(raw_row, CATEGORY_HEADERS)
        display_text = " ".join(v for v in [merchant, description, provider_category] if v)
        fingerprint = _fingerprint(tx_date, amount, currency_code, display_text, external_id)
        duplicate_status = "none"
        duplicate_expense_id = None
        if fingerprint and fingerprint in seen_fingerprints:
            duplicate_status = "in_batch"
        elif error is None:
            duplicate_expense_id = await _existing_duplicate_id(db, current_user.family_id, tx_date, amount, display_text)
            if duplicate_expense_id:
                duplicate_status = "existing"
        if fingerprint:
            seen_fingerprints.add(fingerprint)

        row_status = "error" if error else "pending"
        if error:
            error_rows += 1
        else:
            valid_rows += 1
        if duplicate_status != "none":
            duplicate_rows += 1

        matched_rule = _rule_for_text(display_text, merchant_rules)
        suggested_category_id = matched_rule.category_id if matched_rule else _suggest_category_id(display_text, by_category_name, fallback_category_id, provider_category)
        suggested_user_id = matched_rule.user_id if matched_rule and matched_rule.user_id else _suggest_user_id(display_text, members)
        suggestion_source = "merchant_rule" if matched_rule else ("provider" if provider_category else "keyword")
        suggestion_confidence = 0.95 if matched_rule else (0.72 if provider_category else 0.60)
        if error is None and not matched_rule and accounting_ai.is_configured:
            ai_suggestion = await accounting_ai.suggest_category(
                merchant=merchant,
                description=description,
                provider_category=provider_category,
                categories=all_categories,
            )
            if ai_suggestion and ai_suggestion.category_id:
                suggested_category_id = ai_suggestion.category_id
                suggestion_confidence = max(suggestion_confidence, ai_suggestion.confidence)
                suggestion_source = "ai"
        needs_review = True

        db.add(ExpenseImportRow(
            batch_id=batch.id,
            row_index=idx,
            status=row_status,
            transaction_date=tx_date,
            amount=amount,
            currency_code=currency_code,
            description=(description or merchant or "")[:255],
            merchant=(merchant or description or "")[:255],
            external_id=(external_id or None),
            fingerprint=fingerprint,
            suggested_category_id=suggested_category_id,
            suggested_user_id=suggested_user_id,
            suggestion_source=suggestion_source,
            suggestion_confidence=suggestion_confidence,
            needs_review=needs_review,
            duplicate_status=duplicate_status,
            duplicate_expense_id=duplicate_expense_id,
            error_message=error,
            raw_data={str(k): (str(v) if v is not None else None) for k, v in raw_row.items()},
        ))

    batch.total_rows = len(parsed_rows)
    batch.valid_rows = valid_rows
    batch.duplicate_rows = duplicate_rows
    batch.error_rows = error_rows
    await db.flush()

    result = await db.execute(
        select(ExpenseImportBatch).options(selectinload(ExpenseImportBatch.rows)).where(ExpenseImportBatch.id == batch.id)
    )
    batch = result.scalar_one()
    return SuccessResponse(data=_batch_response(batch), message="账单解析完成，请预览确认后入账")




def _smart_review_reason(row: ExpenseImportRow) -> str:
    source = row.suggestion_source or "fallback"
    merchant = row.merchant or row.description or f"第 {row.row_index} 行"
    if source == "merchant_rule":
        return f"命中已确认商户规则：{merchant}"
    if source == "ai":
        return f"AI 根据商户/备注给出高置信分类：{merchant}"
    if source == "provider":
        return f"账单来源自带分类可复用：{merchant}"
    if source == "keyword":
        return f"关键词匹配到家庭分类：{merchant}"
    return f"使用默认分类建议：{merchant}"


def _smart_review_response(batch: ExpenseImportBatch) -> ExpenseImportSmartReviewResponse:
    rows = list(batch.rows or [])
    auto_rows = [
        row for row in rows
        if row.status == "pending"
        and not row.error_message
        and row.duplicate_status == "none"
        and row.suggested_category_id is not None
        and float(row.suggestion_confidence or 0) >= 0.85
    ]
    items = [
        ExpenseImportSmartReviewItem(
            row_id=row.id,
            confidence=round(float(row.suggestion_confidence or 0), 2),
            source=row.suggestion_source or "fallback",
            reason=_smart_review_reason(row),
        )
        for row in auto_rows
    ]

    grouped: dict[str, dict[str, Any]] = {}
    for row in auto_rows:
        merchant = (row.merchant or row.description or "未命名商户").strip()[:255]
        key = _merchant_key(merchant) or merchant
        entry = grouped.setdefault(key, {
            "merchant": merchant,
            "count": 0,
            "total_amount": 0.0,
            "category_id": row.suggested_category_id,
            "user_id": row.suggested_user_id,
            "source": row.suggestion_source or "fallback",
            "confidence": 0.0,
        })
        entry["count"] += 1
        entry["total_amount"] += float(row.amount or 0)
        entry["confidence"] = max(float(entry["confidence"]), float(row.suggestion_confidence or 0))

    merchant_groups = [
        ExpenseImportMerchantGroup(
            merchant=value["merchant"],
            count=value["count"],
            total_amount=round(value["total_amount"], 2),
            category_id=value["category_id"],
            user_id=value["user_id"],
            source=value["source"],
            confidence=round(float(value["confidence"]), 2),
        )
        for value in sorted(grouped.values(), key=lambda item: (-item["count"], item["merchant"]))[:12]
    ]
    auto_total = round(sum(float(row.amount or 0) for row in auto_rows), 2)
    duplicate_count = len([row for row in rows if row.duplicate_status != "none" and row.status == "pending"])
    error_count = len([row for row in rows if row.error_message or row.status == "error"])
    summary = f"可一键确认 {len(auto_rows)} 条高置信账单，合计 {auto_total:.2f}；疑似重复 {duplicate_count} 条，错误/需处理 {error_count} 条。"
    return ExpenseImportSmartReviewResponse(
        auto_confirmable_count=len(auto_rows),
        auto_confirmable_total=auto_total,
        duplicate_count=duplicate_count,
        error_count=error_count,
        items=items,
        merchant_groups=merchant_groups,
        summary=summary,
    )


@router.get("/{batch_id}/smart-review", response_model=SuccessResponse[ExpenseImportSmartReviewResponse])
async def get_import_smart_review(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    batch_result = await db.execute(
        select(ExpenseImportBatch)
        .options(selectinload(ExpenseImportBatch.rows))
        .where(ExpenseImportBatch.id == batch_id, ExpenseImportBatch.family_id == current_user.family_id)
    )
    batch = batch_result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入批次不存在")
    return SuccessResponse(data=_smart_review_response(batch), message="智能审核完成")


@router.post("/{batch_id}/rows/{row_id}/ignore", response_model=SuccessResponse[ExpenseImportRowResponse])
async def ignore_import_row(
    batch_id: int,
    row_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    batch = await db.scalar(
        select(ExpenseImportBatch)
        .options(selectinload(ExpenseImportBatch.rows))
        .where(
            ExpenseImportBatch.id == batch_id,
            ExpenseImportBatch.family_id == current_user.family_id,
        )
    )
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入批次不存在")
    row = await db.scalar(select(ExpenseImportRow).where(ExpenseImportRow.id == row_id, ExpenseImportRow.batch_id == batch_id))
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入记录不存在")
    if row.status == "imported":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="已入账记录不能忽略")

    row.status = "ignored"
    row.needs_review = False
    row.error_message = row.error_message or "已手动忽略"
    await _refresh_batch_progress(db, batch)
    return SuccessResponse(data=ExpenseImportRowResponse.model_validate(row), message="已手动忽略")


@router.post("/{batch_id}/confirm", response_model=SuccessResponse[ExpenseImportConfirmResponse])
async def confirm_import_batch(
    batch_id: int,
    payload: ExpenseImportConfirmRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    if not payload.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请选择至少一条记录")

    batch_result = await db.execute(
        select(ExpenseImportBatch)
        .options(selectinload(ExpenseImportBatch.rows))
        .where(ExpenseImportBatch.id == batch_id, ExpenseImportBatch.family_id == current_user.family_id)
    )
    batch = batch_result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入批次不存在")

    row_by_id = {row.id: row for row in batch.rows}
    currency_result = await db.execute(select(Currency))
    currencies_by_code = {c.code.upper(): c for c in currency_result.scalars().all()}
    category_ids = {item.category_id for item in payload.items}
    categories_result = await db.execute(
        select(ExpenseCategory).where(ExpenseCategory.family_id == current_user.family_id, ExpenseCategory.id.in_(category_ids))
    )
    categories = {c.id: c for c in categories_result.scalars().all()}

    imported_ids: list[int] = []
    skipped_count = 0
    errors: list[str] = []

    for item in payload.items:
        row = row_by_id.get(item.row_id)
        if not row:
            errors.append(f"行 {item.row_id} 不属于当前批次")
            continue
        if row.status == "imported":
            skipped_count += 1
            continue
        if row.status == "error":
            errors.append(f"第 {row.row_index} 行无法导入：{row.error_message or '解析错误'}")
            continue
        if row.duplicate_status != "none" and not item.import_duplicate:
            row.status = "skipped"
            skipped_count += 1
            continue
        category = categories.get(item.category_id)
        if not category:
            errors.append(f"第 {row.row_index} 行分类不存在")
            continue

        tx_date = item.expense_date or row.transaction_date
        amount = item.amount if item.amount is not None else (float(row.amount) if row.amount is not None else None)
        if not tx_date or not amount:
            errors.append(f"第 {row.row_index} 行缺少日期或金额")
            continue

        currency = None
        if item.currency_id:
            currency = await db.get(Currency, item.currency_id)
        if not currency:
            currency = currencies_by_code.get((row.currency_code or "CNY").upper()) or currencies_by_code.get("CNY")
        if not currency:
            errors.append(f"第 {row.row_index} 行币种不存在")
            continue

        payer_id = current_user.id
        if item.user_id is not None:
            payer_exists = await db.scalar(select(exists().where(User.id == item.user_id, User.family_id == current_user.family_id)))
            if not payer_exists:
                errors.append(f"第 {row.row_index} 行付款人不存在")
                continue
            payer_id = item.user_id
        elif row.suggested_user_id:
            payer_id = row.suggested_user_id

        description = (item.description if item.description is not None else row.description) or row.merchant or "导入账单"
        expense = Expense(
            family_id=current_user.family_id,
            category_id=category.id,
            user_id=payer_id,
            amount=round(float(amount), 2),
            currency_id=currency.id,
            description=description[:255],
            expense_date=tx_date,
            is_big_expense=bool(category.is_big_expense),
            split_only=False,
        )
        db.add(expense)
        await db.flush()

        split_user_ids = sorted({int(user_id) for user_id in (item.split_user_ids or [])})
        if split_user_ids:
            split_users_result = await db.execute(
                select(User.id).where(User.id.in_(split_user_ids), User.family_id == current_user.family_id)
            )
            valid_split_ids = {int(row_id) for row_id in split_users_result.scalars().all()}
            invalid_split_ids = sorted(set(split_user_ids) - valid_split_ids)
            if invalid_split_ids:
                errors.append(f"第 {row.row_index} 行均摊成员不存在或不在家庭中: {invalid_split_ids}")
                await db.delete(expense)
                continue
            share_amount = round(float(amount) / len(split_user_ids), 2)
            remainder = round(float(amount) - share_amount * len(split_user_ids), 2)
            for split_index, split_user_id in enumerate(split_user_ids):
                db.add(ExpenseSplit(
                    expense_id=expense.id,
                    user_id=split_user_id,
                    share_amount=round(share_amount + (remainder if split_index == 0 else 0), 2),
                    share_percentage=round(100 / len(split_user_ids), 2),
                ))
            await db.flush()

        await rebuild_expense_diamond_spends(db, expense)
        if expense.split_only:
            await sync_split_only_allocations(db, expense.id)
        row.status = "imported"
        row.expense_id = expense.id
        row.transaction_date = tx_date
        row.amount = round(float(amount), 2)
        row.currency_code = currency.code.upper()
        row.description = description[:255]
        row.suggested_category_id = category.id
        row.suggested_user_id = payer_id
        row.raw_data = {**(row.raw_data or {}), "split_user_ids": split_user_ids}
        row.needs_review = False
        await _learn_merchant_rule(
            db,
            family_id=current_user.family_id,
            merchant=row.merchant,
            description=description,
            category_id=category.id,
            user_id=payer_id,
            created_by=current_user.id,
        )
        imported_ids.append(expense.id)

    await db.flush()
    await _refresh_batch_progress(db, batch)
    if imported_ids:
        batch.imported_at = batch.imported_at or datetime.utcnow()
        await invalidate_family_expense_cache(current_user.family_id)

    response = ExpenseImportConfirmResponse(
        imported_count=len(imported_ids),
        skipped_count=skipped_count,
        error_count=len(errors),
        expense_ids=imported_ids,
        errors=errors,
    )
    return SuccessResponse(data=response, message="导入确认完成")
