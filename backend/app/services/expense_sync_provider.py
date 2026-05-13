"""Provider abstraction for transaction sync.

Real providers normalize bank/card transactions into the same review-first
ExpenseImportBatch flow used by file imports. No provider is allowed to create
expenses directly.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, timedelta
from typing import Any, Optional

import httpx

from app.config import settings
from app.models.expense import ExpenseSyncConnection
from app.schemas.expense import ExpenseSyncTransactionInput


class ExpenseSyncProviderNotConfigured(Exception):
    def __init__(self, provider: str, missing_env: list[str]):
        self.provider = provider
        self.missing_env = missing_env
        super().__init__(f"{provider} provider is not configured")


class ExpenseSyncProviderError(Exception):
    """Provider returned an error or unusable payload."""


class ExpenseSyncProvider(ABC):
    provider_key = "unknown"
    display_name = "Unknown"
    sandbox_supported = False

    def missing_env(self) -> list[str]:
        return []

    @property
    def is_configured(self) -> bool:
        return len(self.missing_env()) == 0

    def status(self) -> dict:
        return {
            "provider": self.provider_key,
            "display_name": self.display_name,
            "configured": self.is_configured,
            "missing_env": self.missing_env(),
            "sandbox_supported": self.sandbox_supported,
        }

    @abstractmethod
    async def fetch_transactions(self, connection: ExpenseSyncConnection) -> list[ExpenseSyncTransactionInput]:
        """Return provider-normalized expense transactions for a connection."""


class MockBankProvider(ExpenseSyncProvider):
    provider_key = "manual"
    display_name = "Manual Test Bank"
    sandbox_supported = True

    async def fetch_transactions(self, connection: ExpenseSyncConnection) -> list[ExpenseSyncTransactionInput]:
        today = date.today()
        account_key = connection.external_account_id[:8]
        return [
            ExpenseSyncTransactionInput(
                transaction_date=today - timedelta(days=1),
                amount=5.60,
                currency_code="USD",
                merchant="Starbucks",
                description="Starbucks coffee",
                external_id=f"mock-{account_key}-starbucks-{today.isoformat()}",
                provider_category="Food and Drink",
            ),
            ExpenseSyncTransactionInput(
                transaction_date=today - timedelta(days=2),
                amount=18.42,
                currency_code="USD",
                merchant="MTA",
                description="MTA subway",
                external_id=f"mock-{account_key}-mta-{today.isoformat()}",
                provider_category="Travel",
            ),
            ExpenseSyncTransactionInput(
                transaction_date=today - timedelta(days=3),
                amount=36.99,
                currency_code="USD",
                merchant="Trader Joe's",
                description="Trader Joe's groceries",
                external_id=f"mock-{account_key}-traderjoes-{today.isoformat()}",
                provider_category="Groceries",
            ),
        ]


class PlaidProvider(ExpenseSyncProvider):
    provider_key = "plaid"
    display_name = "Plaid"
    sandbox_supported = True

    def missing_env(self) -> list[str]:
        missing: list[str] = []
        if not settings.PLAID_CLIENT_ID:
            missing.append("PLAID_CLIENT_ID")
        if not settings.PLAID_SECRET.get_secret_value():
            missing.append("PLAID_SECRET")
        if not settings.PLAID_ENV:
            missing.append("PLAID_ENV")
        return missing

    @property
    def base_url(self) -> str:
        env = (settings.PLAID_ENV or "sandbox").lower()
        if env not in {"sandbox", "development", "production"}:
            env = "sandbox"
        return f"https://{env}.plaid.com"

    def _auth_payload(self) -> dict[str, str]:
        missing = self.missing_env()
        if missing:
            raise ExpenseSyncProviderNotConfigured(self.provider_key, missing)
        return {
            "client_id": settings.PLAID_CLIENT_ID,
            "secret": settings.PLAID_SECRET.get_secret_value(),
        }

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
                response = await client.post(f"{self.base_url}{path}", json={**self._auth_payload(), **payload})
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            detail = ""
            try:
                data = exc.response.json()
                detail = data.get("error_message") or data.get("error_code") or ""
            except Exception:
                detail = exc.response.text[:180]
            raise ExpenseSyncProviderError(f"Plaid API error: {detail or exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise ExpenseSyncProviderError(f"Plaid request failed: {exc}") from exc

    def status(self) -> dict:
        data = super().status()
        data["environment"] = (settings.PLAID_ENV or "sandbox").lower()
        return data

    async def create_link_token(self, user_id: int, client_name: str = "Family Hub") -> str:
        data = await self._post(
            "/link/token/create",
            {
                "client_name": client_name,
                "language": "en",
                "country_codes": ["US"],
                "products": ["transactions"],
                "user": {"client_user_id": f"family-hub-user-{user_id}"},
            },
        )
        token = data.get("link_token")
        if not token:
            raise ExpenseSyncProviderError("Plaid did not return a link_token")
        return token

    async def exchange_public_token(self, public_token: str) -> tuple[str, str]:
        data = await self._post("/item/public_token/exchange", {"public_token": public_token})
        access_token = data.get("access_token")
        item_id = data.get("item_id")
        if not access_token or not item_id:
            raise ExpenseSyncProviderError("Plaid did not return an access token")
        return access_token, item_id

    async def get_accounts(self, access_token: str) -> list[dict[str, Any]]:
        data = await self._post("/accounts/get", {"access_token": access_token})
        return data.get("accounts") or []

    async def fetch_transactions(self, connection: ExpenseSyncConnection) -> list[ExpenseSyncTransactionInput]:
        access_token = connection.access_token
        if not access_token:
            raise ExpenseSyncProviderNotConfigured(self.provider_key, ["PLAID_ACCESS_TOKEN"])

        cursor: Optional[str] = connection.sync_cursor
        all_added: list[dict[str, Any]] = []
        next_cursor = cursor
        has_more = True
        pages = 0
        while has_more and pages < 8:
            pages += 1
            payload: dict[str, Any] = {"access_token": access_token, "count": 100}
            if next_cursor:
                payload["cursor"] = next_cursor
            data = await self._post("/transactions/sync", payload)
            all_added.extend(data.get("added") or [])
            next_cursor = data.get("next_cursor") or next_cursor
            has_more = bool(data.get("has_more"))

        if next_cursor:
            connection.sync_cursor = next_cursor

        transactions: list[ExpenseSyncTransactionInput] = []
        for tx in all_added:
            if tx.get("account_id") != connection.external_account_id:
                continue
            amount = float(tx.get("amount") or 0)
            if amount <= 0:
                # Plaid negative amounts are credits/income; Family Hub expense sync only imports expenses.
                continue
            tx_date = tx.get("date") or tx.get("authorized_date")
            if not tx_date:
                continue
            merchant = tx.get("merchant_name") or tx.get("name") or "Plaid transaction"
            categories = tx.get("category") or []
            transactions.append(
                ExpenseSyncTransactionInput(
                    transaction_date=date.fromisoformat(tx_date),
                    amount=round(amount, 2),
                    currency_code=(tx.get("iso_currency_code") or "USD")[:3].upper(),
                    merchant=merchant[:255],
                    description=(tx.get("name") or merchant)[:255],
                    external_id=(tx.get("transaction_id") or "")[:128],
                    provider_category=(" / ".join(categories) if categories else None),
                )
            )
        return transactions


class UnconfiguredProviderShell(ExpenseSyncProvider):
    def __init__(self, provider_key: str, display_name: str, missing_env_names: list[str], sandbox_supported: bool = True):
        self.provider_key = provider_key
        self.display_name = display_name
        self._missing_env_names = missing_env_names
        self.sandbox_supported = sandbox_supported

    def missing_env(self) -> list[str]:
        missing: list[str] = []
        for name in self._missing_env_names:
            value = getattr(settings, name, "")
            if hasattr(value, "get_secret_value"):
                value = value.get_secret_value()
            if not value:
                missing.append(name)
        return missing

    async def fetch_transactions(self, connection: ExpenseSyncConnection) -> list[ExpenseSyncTransactionInput]:
        missing = self.missing_env()
        if missing:
            raise ExpenseSyncProviderNotConfigured(self.provider_key, missing)
        raise NotImplementedError(f"{self.display_name} sync shell is configured but not connected yet")


_PROVIDER_MAP: dict[str, ExpenseSyncProvider] = {
    "manual": MockBankProvider(),
    "mock": MockBankProvider(),
    "plaid": PlaidProvider(),
    "finicity": UnconfiguredProviderShell("finicity", "Finicity", ["FINICITY_PARTNER_ID", "FINICITY_PARTNER_SECRET", "FINICITY_APP_KEY"]),
    "teller": UnconfiguredProviderShell("teller", "Teller", ["TELLER_APPLICATION_ID", "TELLER_SIGNING_SECRET"]),
}


def list_expense_sync_providers() -> list[dict]:
    seen: set[str] = set()
    providers: list[dict] = []
    for provider in _PROVIDER_MAP.values():
        if provider.provider_key in seen:
            continue
        seen.add(provider.provider_key)
        if provider.provider_key in {"manual", "mock"}:
            continue
        providers.append(provider.status())
    return providers


def get_expense_sync_provider(provider: str) -> ExpenseSyncProvider:
    key = (provider or "manual").lower()
    if key not in _PROVIDER_MAP:
        raise ExpenseSyncProviderNotConfigured(key, ["SUPPORTED_PROVIDER"])
    return _PROVIDER_MAP[key]


def get_plaid_provider() -> PlaidProvider:
    provider = get_expense_sync_provider("plaid")
    if not isinstance(provider, PlaidProvider):
        raise ExpenseSyncProviderNotConfigured("plaid", ["PLAID_PROVIDER"])
    return provider
