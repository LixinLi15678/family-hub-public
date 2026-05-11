"""
Data export routes
"""
import csv
import io
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.expense import Expense, ExpenseSplit, Income
from app.models.user import User
from app.utils.security import get_current_user

router = APIRouter(prefix="/export", tags=["Export"])


CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _ensure_family(current_user: User) -> int:
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not in a family")
    return int(current_user.family_id)


def _next_month_start(d: date) -> date:
    if d.month == 12:
        return date(d.year + 1, 1, 1)
    return date(d.year, d.month + 1, 1)


def _add_months(month_start: date, delta: int) -> date:
    total = month_start.year * 12 + (month_start.month - 1) + delta
    return date(total // 12, total % 12 + 1, 1)


def _parse_month(value: str, field: str) -> date:
    try:
        parsed = datetime.strptime(value, "%Y-%m").date()
        return date(parsed.year, parsed.month, 1)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field} must be YYYY-MM",
        ) from exc


def _previous_month_range() -> tuple[date, date]:
    current_month = date.today().replace(day=1)
    start = _add_months(current_month, -1)
    return start, _next_month_start(start)


def _csv_bytes(headers: list[str], rows: list[list]) -> bytes:
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def _xlsx_bytes(sheet_name: str, headers: list[str], rows: list[list]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name[:31]
    sheet.append(headers)
    for row in rows:
        sheet.append(row)

    for col_idx, column in enumerate(sheet.columns, start=1):
        max_len = max(len(str(cell.value or "")) for cell in column)
        sheet.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 2, 10), 42)

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return output.getvalue()


def _report_xlsx_bytes(sheets: list[tuple[str, list[str], list[list]]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    default_sheet = workbook.active
    workbook.remove(default_sheet)
    for sheet_name, headers, rows in sheets:
        sheet = workbook.create_sheet(sheet_name[:31])
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        for col_idx, column in enumerate(sheet.columns, start=1):
            max_len = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 2, 10), 42)
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return output.getvalue()


def _download_response(content: bytes, filename: str, export_format: str) -> StreamingResponse:
    media_type = XLSX_MEDIA_TYPE if export_format == "xlsx" else CSV_MEDIA_TYPE
    return StreamingResponse(
        iter([content]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/expenses")
async def export_expenses(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category_id: Optional[int] = None,
    user_id: Optional[int] = None,
    split_user_id: Optional[int] = None,
    user_filter_mode: str = Query("or", pattern="^(or|and)$"),
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export expense records to CSV or Excel."""
    family_id = _ensure_family(current_user)

    query = (
        select(Expense)
        .options(
            selectinload(Expense.category),
            selectinload(Expense.user),
            selectinload(Expense.currency),
            selectinload(Expense.splits).selectinload(ExpenseSplit.user),
        )
        .where(
            Expense.family_id == family_id,
            Expense.allocation_source_id.is_(None),
        )
    )

    if start_date:
        query = query.where(Expense.expense_date >= start_date)
    if end_date:
        query = query.where(Expense.expense_date <= end_date)
    if category_id:
        query = query.where(Expense.category_id == category_id)

    split_exists = None
    if split_user_id:
        split_exists = (
            select(ExpenseSplit.id)
            .where(
                ExpenseSplit.expense_id == Expense.id,
                ExpenseSplit.user_id == split_user_id,
            )
            .exists()
        )
    if user_id and split_exists is not None:
        query = query.where(
            Expense.user_id == user_id,
            split_exists,
        ) if user_filter_mode == "and" else query.where(or_(Expense.user_id == user_id, split_exists))
    elif user_id:
        query = query.where(Expense.user_id == user_id)
    elif split_exists is not None:
        query = query.where(split_exists)

    result = await db.execute(query.order_by(Expense.expense_date.desc(), Expense.id.desc()))
    expenses = result.scalars().all()

    headers = ["日期", "分类", "金额", "币种", "描述", "付款人", "分摊成员", "大额开销", "仅分摊", "创建时间"]
    rows = []
    for expense in expenses:
        split_names = "、".join(split.user.username for split in expense.splits if split.user)
        rows.append([
            str(expense.expense_date),
            expense.category.name if expense.category else "未分类",
            float(expense.amount),
            expense.currency.code if expense.currency else "",
            expense.description or "",
            expense.user.username if expense.user else "",
            split_names,
            "是" if expense.is_big_expense else "否",
            "是" if expense.split_only else "否",
            expense.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        ])

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"expenses_{stamp}.{format}"
    content = _xlsx_bytes("账单", headers, rows) if format == "xlsx" else _csv_bytes(headers, rows)
    return _download_response(content, filename, format)


@router.get("/incomes")
async def export_incomes(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export income records to CSV or Excel."""
    family_id = _ensure_family(current_user)

    query = (
        select(Income)
        .options(selectinload(Income.user), selectinload(Income.currency))
        .where(Income.family_id == family_id)
    )
    if start_date:
        query = query.where(Income.income_date >= start_date)
    if end_date:
        query = query.where(Income.income_date <= end_date)

    result = await db.execute(query.order_by(Income.income_date.desc(), Income.id.desc()))
    incomes = result.scalars().all()

    headers = ["日期", "金额", "币种", "来源", "描述", "大额预留", "记录人", "创建时间"]
    rows = [[
        str(income.income_date),
        float(income.amount),
        income.currency.code if income.currency else "",
        income.source or "",
        income.description or "",
        float(income.big_expense_reserved or 0),
        income.user.username if income.user else "",
        income.created_at.strftime("%Y-%m-%d %H:%M:%S"),
    ] for income in incomes]

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"incomes_{stamp}.{format}"
    content = _xlsx_bytes("收入", headers, rows) if format == "xlsx" else _csv_bytes(headers, rows)
    return _download_response(content, filename, format)


async def _statistics_rows(db: AsyncSession, family_id: int, start: Optional[date], end_exclusive: Optional[date]):
    expense_query = (
        select(Expense)
        .options(selectinload(Expense.category), selectinload(Expense.currency))
        .where(
            Expense.family_id == family_id,
            Expense.allocation_source_id.is_(None),
            Expense.split_only.is_(False),
        )
    )
    income_query = select(Income).options(selectinload(Income.currency)).where(Income.family_id == family_id)
    if start:
        expense_query = expense_query.where(Expense.expense_date >= start)
        income_query = income_query.where(Income.income_date >= start)
    if end_exclusive:
        expense_query = expense_query.where(Expense.expense_date < end_exclusive)
        income_query = income_query.where(Income.income_date < end_exclusive)

    expenses = (await db.execute(expense_query)).scalars().all()
    incomes = (await db.execute(income_query)).scalars().all()

    monthly: dict[str, dict[str, float]] = {}
    category_totals: dict[str, float] = {}
    income_totals: dict[str, float] = {}

    for expense in expenses:
        key = expense.expense_date.strftime("%Y-%m")
        monthly.setdefault(key, {"income": 0.0, "expense": 0.0})["expense"] += float(expense.amount)
        cat_name = expense.category.name if expense.category else "未分类"
        category_totals[cat_name] = category_totals.get(cat_name, 0.0) + float(expense.amount)
    for income in incomes:
        key = income.income_date.strftime("%Y-%m")
        monthly.setdefault(key, {"income": 0.0, "expense": 0.0})["income"] += float(income.amount)
        source = income.source or "其他"
        income_totals[source] = income_totals.get(source, 0.0) + float(income.amount)

    monthly_rows = []
    for key in sorted(monthly):
        income = monthly[key]["income"]
        expense = monthly[key]["expense"]
        monthly_rows.append([key, income, expense, income - expense])

    total_expense = sum(category_totals.values())
    total_income = sum(income_totals.values())
    category_rows = [[name, amount, f"{(amount / total_expense * 100):.1f}%" if total_expense else "0.0%"] for name, amount in sorted(category_totals.items(), key=lambda item: item[1], reverse=True)]
    income_rows = [[name, amount, f"{(amount / total_income * 100):.1f}%" if total_income else "0.0%"] for name, amount in sorted(income_totals.items(), key=lambda item: item[1], reverse=True)]
    summary_rows = [
        ["总收入", total_income],
        ["总支出", total_expense],
        ["结余", total_income - total_expense],
        ["支出笔数", len(expenses)],
        ["收入笔数", len(incomes)],
    ]
    return summary_rows, monthly_rows, category_rows, income_rows


@router.get("/statistics")
async def export_statistics(
    start_month: Optional[str] = None,
    end_month: Optional[str] = None,
    all: bool = Query(False),
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export financial statistics for a month range. Defaults to previous month."""
    family_id = _ensure_family(current_user)

    if all:
        start = None
        end_exclusive = None
        label = "all"
    elif start_month or end_month:
        start = _parse_month(start_month or end_month or "", "start_month")
        end_start = _parse_month(end_month or start_month or "", "end_month")
        if start > end_start:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="start_month cannot be after end_month")
        end_exclusive = _next_month_start(end_start)
        label = f"{start.strftime('%Y%m')}_{end_start.strftime('%Y%m')}"
    else:
        start, end_exclusive = _previous_month_range()
        label = start.strftime("%Y%m")

    summary_rows, monthly_rows, category_rows, income_rows = await _statistics_rows(db, family_id, start, end_exclusive)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"statistics_{label}_{stamp}.{format}"

    if format == "xlsx":
        content = _report_xlsx_bytes([
            ("总览", ["项目", "数值"], summary_rows),
            ("月度趋势", ["月份", "收入", "支出", "结余"], monthly_rows),
            ("支出分类", ["分类", "金额", "占比"], category_rows),
            ("收入来源", ["来源", "金额", "占比"], income_rows),
        ])
    else:
        output = io.StringIO()
        output.write("\ufeff")
        writer = csv.writer(output)
        writer.writerow(["== 总览 =="])
        writer.writerow(["项目", "数值"])
        writer.writerows(summary_rows)
        writer.writerow([])
        writer.writerow(["== 月度趋势 =="])
        writer.writerow(["月份", "收入", "支出", "结余"])
        writer.writerows(monthly_rows)
        writer.writerow([])
        writer.writerow(["== 支出分类 =="])
        writer.writerow(["分类", "金额", "占比"])
        writer.writerows(category_rows)
        writer.writerow([])
        writer.writerow(["== 收入来源 =="])
        writer.writerow(["来源", "金额", "占比"])
        writer.writerows(income_rows)
        content = output.getvalue().encode("utf-8")

    return _download_response(content, filename, format)


@router.get("/monthly-report")
async def export_monthly_report(
    year: int,
    month: int,
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Backward-compatible monthly report endpoint."""
    start_month = f"{year:04d}-{month:02d}"
    return await export_statistics(
        start_month=start_month,
        end_month=start_month,
        all=False,
        format=format,
        db=db,
        current_user=current_user,
    )
