"""
Expense and Income schemas
"""
from datetime import datetime, date
from typing import Optional, List, Any
from pydantic import BaseModel, Field


# Expense Category Schemas
class ExpenseCategoryCreate(BaseModel):
    """Schema for creating expense category"""
    name: str = Field(..., min_length=1, max_length=50)
    type: str = Field(..., pattern="^(fixed|supplementary|optional)$")
    parent_id: Optional[int] = None
    icon: Optional[str] = None
    sort_order: int = 0
    is_big_expense: bool = False


class ExpenseCategoryResponse(BaseModel):
    """Schema for expense category response"""
    id: int
    family_id: int
    name: str
    type: str
    parent_id: Optional[int] = None
    icon: Optional[str] = None
    sort_order: int
    is_big_expense: bool = False
    children: Optional[List["ExpenseCategoryResponse"]] = None

    class Config:
        from_attributes = True


# Expense Split Schemas
class ExpenseSplitCreate(BaseModel):
    """Schema for creating expense split"""
    user_id: int
    share_amount: float = Field(..., gt=0)
    share_percentage: Optional[float] = Field(None, ge=0, le=100)


class ExpenseSplitResponse(BaseModel):
    """Schema for expense split response"""
    id: int
    expense_id: int
    user_id: int
    share_amount: float
    share_percentage: Optional[float] = None
    is_paid: bool
    paid_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# Expense Schemas
class ExpenseCreate(BaseModel):
    """Schema for creating expense"""
    category_id: int
    amount: float = Field(..., gt=0)
    currency_id: int
    user_id: Optional[int] = None  # 付款人，如不传则使用当前用户
    description: Optional[str] = Field(None, max_length=255)
    expense_date: date
    is_big_expense: Optional[bool] = None  # 显式标记，如不传则沿用分类标记
    split_only: bool = False  # 仅用于分摊结算，不计入统计；列表展示原始记录用于历史追踪
    splits: Optional[List[ExpenseSplitCreate]] = None


class ExpenseUpdate(BaseModel):
    """Schema for updating expense"""
    category_id: Optional[int] = None
    amount: Optional[float] = Field(None, gt=0)
    currency_id: Optional[int] = None
    description: Optional[str] = Field(None, max_length=255)
    expense_date: Optional[date] = None
    is_settled: Optional[bool] = None
    is_big_expense: Optional[bool] = None
    split_only: Optional[bool] = None
    user_id: Optional[int] = None
    version: int  # Required for optimistic locking


class ExpenseResponse(BaseModel):
    """Schema for expense response"""
    id: int
    family_id: int
    category_id: int
    user_id: int
    allocation_source_id: Optional[int] = None
    allocation_payer_id: Optional[int] = None
    amount: float
    currency_id: int
    description: Optional[str] = None
    expense_date: date
    is_settled: bool
    is_big_expense: bool
    split_only: bool = False
    big_expense_balance: Optional[float] = None
    big_expense_overdrawn: Optional[bool] = None
    big_expense_balance_before: Optional[float] = None
    version: int
    created_at: datetime
    updated_at: datetime
    splits: Optional[List[ExpenseSplitResponse]] = None

    class Config:
        from_attributes = True


# Income Schemas
# Expense Import Schemas
class ExpenseImportRowResponse(BaseModel):
    """Parsed import row shown in the review table before confirmation."""
    id: int
    batch_id: int
    row_index: int
    status: str
    expense_id: Optional[int] = None
    transaction_date: Optional[date] = None
    amount: Optional[float] = None
    currency_code: str = "CNY"
    description: Optional[str] = None
    merchant: Optional[str] = None
    external_id: Optional[str] = None
    fingerprint: Optional[str] = None
    suggested_category_id: Optional[int] = None
    suggested_user_id: Optional[int] = None
    suggestion_source: str = "fallback"
    suggestion_confidence: float = 0.50
    needs_review: bool = True
    duplicate_status: str = "none"
    duplicate_expense_id: Optional[int] = None
    error_message: Optional[str] = None
    raw_data: Optional[dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ExpenseMerchantRuleResponse(BaseModel):
    id: int
    family_id: int
    merchant_key: str
    display_merchant: str
    category_id: int
    user_id: Optional[int] = None
    is_active: bool
    confidence: float
    match_count: int
    created_by: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ExpenseMerchantRuleUpdate(BaseModel):
    category_id: Optional[int] = None
    user_id: Optional[int] = None
    is_active: Optional[bool] = None


class ExpenseImportBatchResponse(BaseModel):
    """Import batch with summary and optional row previews."""
    id: int
    family_id: int
    created_by: int
    source: str
    filename: Optional[str] = None
    file_type: str
    status: str
    total_rows: int
    valid_rows: int
    duplicate_rows: int
    error_rows: int
    imported_rows: int
    created_at: datetime
    imported_at: Optional[datetime] = None
    rows: Optional[List[ExpenseImportRowResponse]] = None

    class Config:
        from_attributes = True


class ExpenseImportPendingResponse(BaseModel):
    batches: List[ExpenseImportBatchResponse]
    rows: List[ExpenseImportRowResponse]


class ExpenseImportConfirmItem(BaseModel):
    """A reviewed row to import, with user-overridable fields."""
    row_id: int
    category_id: int
    currency_id: Optional[int] = None
    user_id: Optional[int] = None
    description: Optional[str] = Field(None, max_length=255)
    expense_date: Optional[date] = None
    amount: Optional[float] = Field(None, gt=0)
    split_user_ids: Optional[List[int]] = None
    import_duplicate: bool = False


class ExpenseImportConfirmRequest(BaseModel):
    """Confirm selected rows and create real expense records."""
    items: List[ExpenseImportConfirmItem]


class ExpenseImportConfirmResponse(BaseModel):
    imported_count: int
    skipped_count: int
    error_count: int
    expense_ids: List[int]
    errors: List[str]


class ExpenseImportSmartReviewItem(BaseModel):
    """A pending import row with enough signal to be safely batch-confirmed."""
    row_id: int
    confidence: float
    source: str
    reason: str


class ExpenseImportMerchantGroup(BaseModel):
    merchant: str
    count: int
    total_amount: float
    category_id: Optional[int] = None
    user_id: Optional[int] = None
    source: str
    confidence: float


class ExpenseImportSmartReviewResponse(BaseModel):
    auto_confirmable_count: int
    auto_confirmable_total: float
    duplicate_count: int
    error_count: int
    items: List[ExpenseImportSmartReviewItem]
    merchant_groups: List[ExpenseImportMerchantGroup]
    summary: str


# Expense Sync Schemas
class ExpenseSyncConnectionCreate(BaseModel):
    """Create an external transaction sync connection."""
    provider: str = Field("plaid", max_length=30)
    institution_name: str = Field(..., min_length=1, max_length=120)
    account_name: str = Field(..., min_length=1, max_length=120)
    account_mask: Optional[str] = Field(None, max_length=10)
    external_account_id: Optional[str] = Field(None, max_length=128)
    sync_start_date: Optional[date] = None


class ExpenseSyncConnectionUpdate(BaseModel):
    status: Optional[str] = Field(None, pattern="^(active|disabled|deleted)$")
    account_name: Optional[str] = Field(None, min_length=1, max_length=120)
    sync_start_date: Optional[date] = None


class ExpenseSyncConnectionResponse(BaseModel):
    id: int
    family_id: int
    created_by: int
    owner_user_id: int
    configured_by: Optional[int] = None
    setup_source: str = "self"
    provider: str
    institution_name: str
    account_name: str
    account_mask: Optional[str] = None
    external_account_id: str
    provider_item_id: Optional[str] = None
    status: str
    sync_cursor: Optional[str] = None
    sync_start_date: Optional[date] = None
    last_sync_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ExpenseSyncTransactionInput(BaseModel):
    transaction_date: date
    amount: float = Field(..., gt=0)
    currency_code: str = Field("USD", min_length=3, max_length=3)
    description: Optional[str] = Field(None, max_length=255)
    merchant: Optional[str] = Field(None, max_length=255)
    external_id: Optional[str] = Field(None, max_length=128)
    provider_category: Optional[str] = Field(None, max_length=120)


class ExpenseSyncRunRequest(BaseModel):
    """Optional provider override payload. If transactions is omitted, the configured provider is used."""
    transactions: Optional[List[ExpenseSyncTransactionInput]] = None


class PlaidLinkTokenResponse(BaseModel):
    link_token: str


class PlaidExchangeRequest(BaseModel):
    public_token: str = Field(..., min_length=1)
    sync_start_date: Optional[date] = None
    institution_name: Optional[str] = Field(None, max_length=120)


class PlaidExchangeResponse(BaseModel):
    connections: List[ExpenseSyncConnectionResponse]


class ExpenseSyncLogResponse(BaseModel):
    id: int
    family_id: int
    connection_id: int
    batch_id: Optional[int] = None
    status: str
    provider: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    fetched_count: int
    created_count: int
    duplicate_count: int
    error_count: int
    message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ExpenseSyncRunResponse(BaseModel):
    connection: ExpenseSyncConnectionResponse
    batch: Optional[ExpenseImportBatchResponse] = None
    log: ExpenseSyncLogResponse


class IncomeCreate(BaseModel):
    """Schema for creating income"""
    amount: float = Field(..., gt=0)
    currency_id: int
    source: Optional[str] = Field(None, max_length=100)
    income_date: date
    description: Optional[str] = Field(None, max_length=255)
    reserve_mode: Optional[str] = Field(None, pattern="^(percent|fixed|none)?$")
    reserve_value: Optional[float] = Field(None, ge=0)


class IncomeUpdate(BaseModel):
    """Schema for updating income"""
    amount: Optional[float] = Field(None, gt=0)
    currency_id: Optional[int] = None
    source: Optional[str] = Field(None, max_length=100)
    income_date: Optional[date] = None
    description: Optional[str] = Field(None, max_length=255)
    reserve_mode: Optional[str] = Field(None, pattern="^(percent|fixed|none)?$")
    reserve_value: Optional[float] = Field(None, ge=0)


class IncomeResponse(BaseModel):
    """Schema for income response"""
    id: int
    family_id: int
    user_id: int
    amount: float
    currency_id: int
    currency_code: Optional[str] = None
    source: Optional[str] = None
    income_date: date
    description: Optional[str] = None
    reserve_mode: Optional[str] = None
    reserve_value: Optional[float] = None
    big_expense_reserved: float
    created_at: datetime

    class Config:
        from_attributes = True


# Statistics Schemas
class MonthlyStats(BaseModel):
    """Monthly statistics"""
    year: int
    month: int
    total_expense: float
    total_income: float
    balance: float
    essential_expense: float = 0
    supplementary_expense: float = 0
    optional_expense: float = 0
    expense_by_category: dict
    big_expense_reserved: float
    big_expense_expense: float
    big_expense_balance: float
    big_expense_balance_total: Optional[float] = None
    big_expense_balance_month: Optional[float] = None


class SplitSettlement(BaseModel):
    """Net settlement between two users for shared expenses"""
    from_user_id: int
    to_user_id: int
    amount: float


class CategoryStats(BaseModel):
    """Category statistics"""
    category_id: Optional[int] = None  # None 表示未分类
    category_name: str
    total_amount: float
    percentage: float
    count: int


class BigExpenseHistoryItem(BaseModel):
    """History item for big expense budget"""
    year: int
    month: int
    reserved: float
    spent: float
    balance_month: float


class BigExpenseBudgetSummary(BaseModel):
    """Summary of big expense budget and history"""
    balance_total: float
    overdrawn: bool
    history: List[BigExpenseHistoryItem]
