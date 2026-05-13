"""
Expense, Income, and Category models
"""
from datetime import datetime, date
from typing import Optional
from sqlalchemy import String, Integer, Numeric, Boolean, Date, DateTime, ForeignKey, Text, UniqueConstraint, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ExpenseCategory(Base):
    """Expense category table - three-level classification"""
    __tablename__ = "expense_categories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # fixed/supplementary/optional
    is_big_expense: Mapped[bool] = mapped_column(Boolean, default=False)  # 是否大额开销类目
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("expense_categories.id"), nullable=True)
    icon: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    # Relationships
    family = relationship("Family", back_populates="expense_categories")
    parent = relationship("ExpenseCategory", remote_side="ExpenseCategory.id", backref="children")
    expenses = relationship("Expense", back_populates="category")

    def __repr__(self) -> str:
        return f"<ExpenseCategory(id={self.id}, name='{self.name}', type='{self.type}')>"


class Expense(Base):
    """Expense record table"""
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("expense_categories.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    # For split-only allocation: derived per-user expenses point back to the source split-only expense
    allocation_source_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    allocation_payer_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency_id: Mapped[int] = mapped_column(ForeignKey("currencies.id"), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_settled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_big_expense: Mapped[bool] = mapped_column(Boolean, default=False)  # 是否大额开销支出
    split_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # 仅用于分摊结算，不计入统计
    version: Mapped[int] = mapped_column(Integer, default=1)  # Optimistic locking
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    family = relationship("Family", back_populates="expenses")
    category = relationship("ExpenseCategory", back_populates="expenses")
    user = relationship("User", back_populates="expenses", foreign_keys=[user_id])
    currency = relationship("Currency", back_populates="expenses")
    splits = relationship("ExpenseSplit", back_populates="expense", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Expense(id={self.id}, amount={self.amount}, date={self.expense_date})>"


class ExpenseSplit(Base):
    """Expense split table - for splitting costs among users"""
    __tablename__ = "expense_splits"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("expenses.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    share_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    share_percentage: Mapped[Optional[float]] = mapped_column(Numeric(5, 2), nullable=True)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Relationships
    expense = relationship("Expense", back_populates="splits")
    user = relationship("User", back_populates="expense_splits")

    def __repr__(self) -> str:
        return f"<ExpenseSplit(id={self.id}, user_id={self.user_id}, amount={self.share_amount})>"


class ExpenseDiamondSpend(Base):
    """Diamond spend derived from ledger expenses (used for level progression)"""
    __tablename__ = "expense_diamond_spends"
    __table_args__ = (
        UniqueConstraint("expense_id", "user_id", name="uq_expense_diamond_spend"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("expenses.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    original_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    original_currency_id: Mapped[int] = mapped_column(ForeignKey("currencies.id"), nullable=False)
    amount_cny: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    diamonds: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    expense = relationship("Expense", foreign_keys=[expense_id])
    user = relationship("User", foreign_keys=[user_id])
    currency = relationship("Currency", foreign_keys=[original_currency_id])

    def __repr__(self) -> str:
        return f"<ExpenseDiamondSpend(expense_id={self.expense_id}, user_id={self.user_id}, diamonds={self.diamonds})>"


class ExpenseMerchantRule(Base):
    """Family-level merchant classification rule learned from confirmed imports."""
    __tablename__ = "expense_merchant_rules"
    __table_args__ = (
        UniqueConstraint("family_id", "merchant_key", name="uq_expense_merchant_rule_family_key"),
        Index("ix_expense_merchant_rules_family_active", "family_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False, index=True)
    merchant_key: Mapped[str] = mapped_column(String(160), nullable=False)
    display_merchant: Mapped[str] = mapped_column(String(255), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("expense_categories.id"), nullable=False)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False, default=0.95)
    match_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    category = relationship("ExpenseCategory", foreign_keys=[category_id])
    user = relationship("User", foreign_keys=[user_id])
    creator = relationship("User", foreign_keys=[created_by])
    def __repr__(self) -> str:
        return f"<ExpenseMerchantRule(id={self.id}, merchant='{self.display_merchant}', active={self.is_active})>"




class ExpenseImportIgnoreRule(Base):
    """Family-level rule for transactions that should stay out of import selection."""
    __tablename__ = "expense_import_ignore_rules"
    __table_args__ = (
        UniqueConstraint("family_id", "merchant_key", name="uq_expense_import_ignore_rule_family_key"),
        Index("ix_expense_import_ignore_rules_family_active", "family_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False, index=True)
    merchant_key: Mapped[str] = mapped_column(String(160), nullable=False)
    display_merchant: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    match_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    creator = relationship("User", foreign_keys=[created_by])

    def __repr__(self) -> str:
        return f"<ExpenseImportIgnoreRule(id={self.id}, merchant='{self.display_merchant}', active={self.is_active})>"


class ExpenseImportBatch(Base):
    """Uploaded bill/statement import batch for review before creating expenses."""
    __tablename__ = "expense_import_batches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="unknown")
    filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False, default="csv")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    imported_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    rows = relationship("ExpenseImportRow", back_populates="batch", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<ExpenseImportBatch(id={self.id}, source='{self.source}', status='{self.status}')>"


class ExpenseImportRow(Base):
    """Parsed transaction row awaiting user confirmation."""
    __tablename__ = "expense_import_rows"
    __table_args__ = (
        UniqueConstraint("batch_id", "row_index", name="uq_expense_import_row_index"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("expense_import_batches.id"), nullable=False, index=True)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    expense_id: Mapped[Optional[int]] = mapped_column(ForeignKey("expenses.id"), nullable=True, index=True)
    transaction_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    amount: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    merchant: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    suggested_category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("expense_categories.id"), nullable=True)
    suggested_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    suggestion_source: Mapped[str] = mapped_column(String(30), nullable=False, default="fallback")
    suggestion_confidence: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False, default=0.50)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    duplicate_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    duplicate_expense_id: Mapped[Optional[int]] = mapped_column(ForeignKey("expenses.id"), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    batch = relationship("ExpenseImportBatch", back_populates="rows")
    expense = relationship("Expense", foreign_keys=[expense_id])
    duplicate_expense = relationship("Expense", foreign_keys=[duplicate_expense_id])
    suggested_category = relationship("ExpenseCategory", foreign_keys=[suggested_category_id])
    suggested_user = relationship("User", foreign_keys=[suggested_user_id])

    def __repr__(self) -> str:
        return f"<ExpenseImportRow(id={self.id}, amount={self.amount}, date={self.transaction_date})>"


class ExpenseSyncConnection(Base):
    """Family-level external transaction sync connection.

    This is provider-neutral for now. Real Plaid/Finicity credentials can be
    attached later; stage 2 starts by letting synced transactions flow into the
    same pending-review import queue used by file imports.
    """
    __tablename__ = "expense_sync_connections"
    __table_args__ = (
        UniqueConstraint("family_id", "owner_user_id", "provider", "external_account_id", name="uq_expense_sync_connection_owner_provider_account"),
        Index("ix_expense_sync_connections_family_status", "family_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    configured_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    setup_source: Mapped[str] = mapped_column(String(20), nullable=False, default="self")
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    institution_name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_mask: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    external_account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    access_token: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    provider_item_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    sync_cursor: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sync_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    creator = relationship("User", foreign_keys=[created_by])
    owner = relationship("User", foreign_keys=[owner_user_id])
    configurer = relationship("User", foreign_keys=[configured_by])

    def __repr__(self) -> str:
        return f"<ExpenseSyncConnection(id={self.id}, provider='{self.provider}', status='{self.status}')>"


class ExpenseSyncLog(Base):
    """Audit log for each transaction sync attempt."""
    __tablename__ = "expense_sync_logs"
    __table_args__ = (
        Index("ix_expense_sync_logs_connection_created", "connection_id", "created_at"),
        Index("ix_expense_sync_logs_family_created", "family_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False, index=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("expense_sync_connections.id"), nullable=False, index=True)
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("expense_import_batches.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="success")
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    fetched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    connection = relationship("ExpenseSyncConnection")
    batch = relationship("ExpenseImportBatch")

    def __repr__(self) -> str:
        return f"<ExpenseSyncLog(id={self.id}, connection_id={self.connection_id}, status='{self.status}')>"


class Income(Base):
    """Income record table"""
    __tablename__ = "incomes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency_id: Mapped[int] = mapped_column(ForeignKey("currencies.id"), nullable=False)
    source: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # Salary source, etc.
    income_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    big_expense_reserved: Mapped[float] = mapped_column(Numeric(12, 2), default=0)  # 本次收入划入的大额开销预留
    reserve_mode: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # percent/fixed/none
    reserve_value: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)  # 百分比或固定值
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    family = relationship("Family", back_populates="incomes")
    user = relationship("User", back_populates="incomes")
    currency = relationship("Currency", back_populates="incomes")

    def __repr__(self) -> str:
        return f"<Income(id={self.id}, amount={self.amount}, date={self.income_date})>"
