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
from app.models.expense import Expense, ExpenseCategory, ExpenseImportBatch, ExpenseImportRow
from app.models.user import User
from app.schemas.common import SuccessResponse
from app.schemas.expense import (
    ExpenseImportBatchResponse,
    ExpenseImportConfirmRequest,
    ExpenseImportConfirmResponse,
    ExpenseImportRowResponse,
)
from app.services.level_service import rebuild_expense_diamond_spends
from app.services.split_allocation_service import sync_split_only_allocations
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


async def _load_category_suggestions(db: AsyncSession, family_id: int) -> tuple[dict[str, int], Optional[int]]:
    await seed_expense_categories(db, family_id)
    result = await db.execute(select(ExpenseCategory).where(ExpenseCategory.family_id == family_id))
    categories = result.scalars().all()
    by_name = {c.name: c.id for c in categories}
    fallback = by_name.get("其他") or (categories[0].id if categories else None)
    return by_name, fallback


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


def _batch_summary_response(batch: ExpenseImportBatch) -> ExpenseImportBatchResponse:
    return ExpenseImportBatchResponse(
        id=batch.id,
        family_id=batch.family_id,
        created_by=batch.created_by,
        source=batch.source,
        filename=batch.filename,
        file_type=batch.file_type,
        status=batch.status,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        duplicate_rows=batch.duplicate_rows,
        error_rows=batch.error_rows,
        imported_rows=batch.imported_rows,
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
        .where(ExpenseImportBatch.family_id == current_user.family_id)
        .order_by(ExpenseImportBatch.created_at.desc())
        .limit(limit)
    )
    return SuccessResponse(data=[_batch_summary_response(b) for b in result.scalars().all()], message="获取成功")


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

    by_category_name, fallback_category_id = await _load_category_suggestions(db, current_user.family_id)
    members_result = await db.execute(select(User).where(User.family_id == current_user.family_id))
    members = members_result.scalars().all()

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
            suggested_category_id=_suggest_category_id(display_text, by_category_name, fallback_category_id, provider_category),
            suggested_user_id=_suggest_user_id(display_text, members),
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
        await rebuild_expense_diamond_spends(db, expense)
        if expense.split_only:
            await sync_split_only_allocations(db, expense.id)
        row.status = "imported"
        row.expense_id = expense.id
        imported_ids.append(expense.id)

    await db.flush()
    batch.imported_rows = await db.scalar(
        select(func.count()).select_from(ExpenseImportRow).where(
            ExpenseImportRow.batch_id == batch.id,
            ExpenseImportRow.status == "imported",
        )
    ) or 0
    if batch.imported_rows > 0:
        batch.status = "imported" if batch.imported_rows >= batch.valid_rows - batch.duplicate_rows else "partial"
        batch.imported_at = datetime.utcnow()
        await invalidate_family_expense_cache(current_user.family_id)

    response = ExpenseImportConfirmResponse(
        imported_count=len(imported_ids),
        skipped_count=skipped_count,
        error_count=len(errors),
        expense_ids=imported_ids,
        errors=errors,
    )
    return SuccessResponse(data=response, message="导入确认完成")
