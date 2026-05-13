"""Tests for transaction sync MVP endpoints."""
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from pydantic import SecretStr

from app.config import settings
from app.schemas.expense import ExpenseSyncTransactionInput


@pytest.fixture
async def auth_headers(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/register",
        json={"username": "syncuser", "email": "sync@example.com", "password": "testpassword123"},
    )
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def family_setup(client: AsyncClient, auth_headers: dict):
    response = await client.post("/api/v1/families", headers=auth_headers, json={"name": "Sync Test Family"})
    assert response.status_code == 200
    return response.json()["data"]


@pytest.mark.asyncio
async def test_create_sync_connection_and_run_demo_sync(client: AsyncClient, auth_headers: dict, family_setup):
    create_response = await client.post(
        "/api/v1/expense-syncs/connections",
        headers=auth_headers,
        json={
            "provider": "manual",
            "institution_name": "Demo Bank",
            "account_name": "Chase-like Card",
            "account_mask": "4242",
        },
    )
    assert create_response.status_code == 201
    connection = create_response.json()["data"]
    assert connection["status"] == "active"

    sync_response = await client.post(
        f"/api/v1/expense-syncs/connections/{connection['id']}/sync",
        headers=auth_headers,
        json={"transactions": None},
    )
    assert sync_response.status_code == 200
    data = sync_response.json()["data"]
    batch = data["batch"]
    assert batch["file_type"] == "sync"
    assert batch["source"] == "sync:manual"
    assert batch["valid_rows"] == 3
    assert len(batch["rows"]) == 3
    assert all(row["status"] == "pending" for row in batch["rows"])
    assert data["connection"]["sync_start_date"] == str(date.today() - timedelta(days=1))


@pytest.mark.asyncio
async def test_sync_is_idempotent_for_existing_pending_transaction(client: AsyncClient, auth_headers: dict, family_setup):
    create_response = await client.post(
        "/api/v1/expense-syncs/connections",
        headers=auth_headers,
        json={"provider": "manual", "institution_name": "Demo Bank", "account_name": "Card", "account_mask": "4242"},
    )
    connection = create_response.json()["data"]
    payload = {
        "transactions": [
            {
                "transaction_date": str(date.today()),
                "amount": 12.34,
                "currency_code": "USD",
                "merchant": "MTA",
                "description": "MTA Subway",
                "external_id": "txn-1",
                "provider_category": "Travel",
            }
        ]
    }

    first = await client.post(f"/api/v1/expense-syncs/connections/{connection['id']}/sync", headers=auth_headers, json=payload)
    second = await client.post(f"/api/v1/expense-syncs/connections/{connection['id']}/sync", headers=auth_headers, json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    first_row = first.json()["data"]["batch"]["rows"][0]
    assert first_row["duplicate_status"] == "none"
    second_data = second.json()["data"]
    assert second_data["batch"] is None
    assert second_data["log"]["duplicate_count"] == 1
    assert second_data["log"]["created_count"] == 0


@pytest.mark.asyncio
async def test_delete_unconfirmed_sync_batch(client: AsyncClient, auth_headers: dict, family_setup):
    create_response = await client.post(
        "/api/v1/expense-syncs/connections",
        headers=auth_headers,
        json={"provider": "manual", "institution_name": "Demo Bank", "account_name": "Delete Test", "account_mask": "9999"},
    )
    connection = create_response.json()["data"]
    sync_response = await client.post(
        f"/api/v1/expense-syncs/connections/{connection['id']}/sync",
        headers=auth_headers,
        json={"transactions": None},
    )
    batch_id = sync_response.json()["data"]["batch"]["id"]

    delete_response = await client.delete(f"/api/v1/expense-imports/{batch_id}", headers=auth_headers)
    assert delete_response.status_code == 200
    assert delete_response.json()["data"]["deleted_rows"] == 3

    get_response = await client.get(f"/api/v1/expense-imports/{batch_id}", headers=auth_headers)
    assert get_response.status_code == 404


@pytest.mark.asyncio
async def test_rollback_imported_sync_batch_only_deletes_linked_expense(client: AsyncClient, auth_headers: dict, family_setup):
    category_response = await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "交通", "type": "fixed", "icon": "🚇"},
    )
    category_id = category_response.json()["data"]["id"]

    create_response = await client.post(
        "/api/v1/expense-syncs/connections",
        headers=auth_headers,
        json={"provider": "manual", "institution_name": "Demo Bank", "account_name": "Rollback Test", "account_mask": "7777"},
    )
    connection = create_response.json()["data"]
    payload = {
        "transactions": [
            {
                "transaction_date": str(date.today()),
                "amount": 22.22,
                "currency_code": "USD",
                "merchant": "MTA",
                "description": "MTA Subway",
                "external_id": "rollback-txn-1",
                "provider_category": "Travel",
            }
        ]
    }
    sync_response = await client.post(f"/api/v1/expense-syncs/connections/{connection['id']}/sync", headers=auth_headers, json=payload)
    batch = sync_response.json()["data"]["batch"]
    row = batch["rows"][0]

    manual_response = await client.post(
        "/api/v1/expenses",
        headers=auth_headers,
        json={
            "category_id": category_id,
            "amount": 22.22,
            "currency_id": 1,
            "description": "MTA Subway",
            "expense_date": str(date.today()),
        },
    )
    assert manual_response.status_code == 200
    manual_expense_id = manual_response.json()["data"]["id"]

    confirm_response = await client.post(
        f"/api/v1/expense-imports/{batch['id']}/confirm",
        headers=auth_headers,
        json={"items": [{"row_id": row["id"], "category_id": category_id, "currency_id": 1}]},
    )
    assert confirm_response.status_code == 200
    imported_expense_id = confirm_response.json()["data"]["expense_ids"][0]
    assert imported_expense_id != manual_expense_id

    rollback_response = await client.post(f"/api/v1/expense-imports/{batch['id']}/rollback", headers=auth_headers)
    assert rollback_response.status_code == 200
    assert rollback_response.json()["data"]["deleted_expenses"] == 1

    imported_get = await client.get(f"/api/v1/expenses/{imported_expense_id}", headers=auth_headers)
    manual_get = await client.get(f"/api/v1/expenses/{manual_expense_id}", headers=auth_headers)
    assert imported_get.status_code == 404
    assert manual_get.status_code == 200

    batch_get = await client.get(f"/api/v1/expense-imports/{batch['id']}", headers=auth_headers)
    assert batch_get.status_code == 200
    rolled_back_batch = batch_get.json()["data"]
    assert rolled_back_batch["status"] == "rolled_back"
    assert rolled_back_batch["imported_rows"] == 0
    assert rolled_back_batch["rows"][0]["status"] == "rolled_back"

    delete_response = await client.delete(f"/api/v1/expense-imports/{batch['id']}", headers=auth_headers)
    assert delete_response.status_code == 200


@pytest.mark.asyncio
async def test_sync_logs_and_disable_connection(client: AsyncClient, auth_headers: dict, family_setup):
    create_response = await client.post(
        "/api/v1/expense-syncs/connections",
        headers=auth_headers,
        json={"provider": "manual", "institution_name": "Demo Bank", "account_name": "Log Test", "account_mask": "1111"},
    )
    connection = create_response.json()["data"]

    sync_response = await client.post(
        f"/api/v1/expense-syncs/connections/{connection['id']}/sync",
        headers=auth_headers,
        json={"transactions": None},
    )
    assert sync_response.status_code == 200
    assert sync_response.json()["data"]["log"]["status"] == "success"
    assert sync_response.json()["data"]["log"]["created_count"] == 3

    logs_response = await client.get(f"/api/v1/expense-syncs/connections/{connection['id']}/logs", headers=auth_headers)
    assert logs_response.status_code == 200
    assert len(logs_response.json()["data"]) >= 1

    disable_response = await client.patch(
        f"/api/v1/expense-syncs/connections/{connection['id']}",
        headers=auth_headers,
        json={"status": "disabled"},
    )
    assert disable_response.status_code == 200
    assert disable_response.json()["data"]["status"] == "disabled"

    blocked_response = await client.post(
        f"/api/v1/expense-syncs/connections/{connection['id']}/sync",
        headers=auth_headers,
        json={"transactions": None},
    )
    assert blocked_response.status_code == 400

    delete_response = await client.delete(f"/api/v1/expense-syncs/connections/{connection['id']}", headers=auth_headers)
    assert delete_response.status_code == 200
    assert delete_response.json()["data"]["status"] == "deleted"

    list_response = await client.get("/api/v1/expense-syncs/connections", headers=auth_headers)
    assert all(item["id"] != connection["id"] for item in list_response.json()["data"])

@pytest.mark.asyncio
async def test_same_demo_account_is_owner_scoped(client: AsyncClient):
    first = await client.post(
        "/api/v1/auth/register",
        json={"username": "syncowner1", "email": "syncowner1@example.com", "password": "testpassword123"},
    )
    h1 = {"Authorization": f"Bearer {first.json()['data']['access_token']}"}
    family_create = await client.post("/api/v1/families", headers=h1, json={"name": "Owner Scoped Family"})

    second = await client.post(
        "/api/v1/auth/register",
        json={"username": "syncowner2", "email": "syncowner2@example.com", "password": "testpassword123"},
    )
    h2 = {"Authorization": f"Bearer {second.json()['data']['access_token']}"}
    await client.post("/api/v1/families/join", headers=h2, json={"invite_code": family_create.json()["data"]["invite_code"]})

    payload = {"provider": "manual", "institution_name": "Demo Bank", "account_name": "Same Card", "account_mask": "4242"}
    c1 = await client.post("/api/v1/expense-syncs/connections", headers=h1, json=payload)
    c2 = await client.post("/api/v1/expense-syncs/connections", headers=h2, json=payload)
    assert c1.status_code == 201
    assert c2.status_code == 201
    assert c1.json()["data"]["id"] != c2.json()["data"]["id"]
    assert c1.json()["data"]["owner_user_id"] != c2.json()["data"]["owner_user_id"]

    list1 = await client.get("/api/v1/expense-syncs/connections", headers=h1)
    list2 = await client.get("/api/v1/expense-syncs/connections", headers=h2)
    assert [item["id"] for item in list1.json()["data"]] == [c1.json()["data"]["id"]]
    assert [item["id"] for item in list2.json()["data"]] == [c2.json()["data"]["id"]]


@pytest.mark.asyncio
async def test_provider_shells_do_not_fallback_to_mock(client: AsyncClient, auth_headers: dict, family_setup, monkeypatch):
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "")
    monkeypatch.setattr(settings, "PLAID_SECRET", SecretStr(""))
    monkeypatch.setattr(settings, "PLAID_ENV", "sandbox")
    providers = await client.get("/api/v1/expense-syncs/providers", headers=auth_headers)
    assert providers.status_code == 200
    plaid = next(item for item in providers.json()["data"] if item["provider"] == "plaid")
    assert plaid["configured"] is False
    assert "PLAID_CLIENT_ID" in plaid["missing_env"]

    create_response = await client.post(
        "/api/v1/expense-syncs/connections",
        headers=auth_headers,
        json={"provider": "plaid", "institution_name": "Plaid Sandbox", "account_name": "Plaid Test", "account_mask": "0000"},
    )
    assert create_response.status_code == 201
    connection = create_response.json()["data"]
    sync_response = await client.post(
        f"/api/v1/expense-syncs/connections/{connection['id']}/sync",
        headers=auth_headers,
        json={"transactions": None},
    )
    assert sync_response.status_code == 400
    assert "provider is not configured" in sync_response.json()["detail"]


@pytest.mark.asyncio
async def test_smart_review_uses_learned_merchant_rule(client: AsyncClient, auth_headers: dict, family_setup):
    category_response = await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "交通", "type": "fixed", "icon": "🚇"},
    )
    category_id = category_response.json()["data"]["id"]

    create_response = await client.post(
        "/api/v1/expense-syncs/connections",
        headers=auth_headers,
        json={"provider": "manual", "institution_name": "Demo Bank", "account_name": "Smart Review Card", "account_mask": "2323"},
    )
    connection = create_response.json()["data"]

    first_payload = {
        "transactions": [
            {
                "transaction_date": str(date.today()),
                "amount": 3.25,
                "currency_code": "USD",
                "merchant": "MTA",
                "description": "MTA Subway",
                "external_id": "smart-rule-1",
                "provider_category": "Travel",
            }
        ]
    }
    first_sync = await client.post(f"/api/v1/expense-syncs/connections/{connection['id']}/sync", headers=auth_headers, json=first_payload)
    first_batch = first_sync.json()["data"]["batch"]
    first_row = first_batch["rows"][0]
    confirm_response = await client.post(
        f"/api/v1/expense-imports/{first_batch['id']}/confirm",
        headers=auth_headers,
        json={"items": [{"row_id": first_row["id"], "category_id": category_id, "currency_id": 1}]},
    )
    assert confirm_response.status_code == 200

    second_payload = {
        "transactions": [
            {
                "transaction_date": str(date.today()),
                "amount": 4.50,
                "currency_code": "USD",
                "merchant": "MTA",
                "description": "MTA Subway Ride",
                "external_id": "smart-rule-2",
                "provider_category": "Travel",
            }
        ]
    }
    second_sync = await client.post(f"/api/v1/expense-syncs/connections/{connection['id']}/sync", headers=auth_headers, json=second_payload)
    second_batch = second_sync.json()["data"]["batch"]
    second_row = second_batch["rows"][0]
    assert second_row["suggestion_source"] == "merchant_rule"
    assert second_row["suggestion_confidence"] >= 0.85

    smart_response = await client.get(f"/api/v1/expense-imports/{second_batch['id']}/smart-review", headers=auth_headers)
    assert smart_response.status_code == 200
    smart = smart_response.json()["data"]
    assert smart["auto_confirmable_count"] == 1
    assert smart["items"][0]["row_id"] == second_row["id"]
    assert smart["merchant_groups"][0]["merchant"] == "MTA"

@pytest.mark.asyncio
async def test_plaid_link_exchange_creates_connections_and_syncs(client: AsyncClient, auth_headers: dict, family_setup, monkeypatch):
    from app.services import expense_sync_provider as provider_module
    from app.services.expense_sync_provider import PlaidProvider

    class FakePlaidProvider(PlaidProvider):
        def missing_env(self):
            return []

        async def create_link_token(self, user_id: int, client_name: str = "Family Hub") -> str:
            return "link-sandbox-test"

        async def exchange_public_token(self, public_token: str):
            assert public_token == "public-sandbox-test"
            return "access-sandbox-test", "item-sandbox-test"

        async def get_accounts(self, access_token: str):
            assert access_token == "access-sandbox-test"
            return [
                {"account_id": "acc-card-1", "name": "Plaid Credit Card", "mask": "1111", "type": "credit"},
                {"account_id": "acc-loan-1", "name": "Plaid Loan", "mask": "2222", "type": "loan"},
            ]

        async def fetch_transactions(self, connection):
            assert connection.access_token == "access-sandbox-test"
            return [ExpenseSyncTransactionInput(
                transaction_date=date.today(),
                amount=9.99,
                currency_code="USD",
                merchant="Plaid Coffee",
                description="Plaid Coffee Shop",
                external_id="plaid-txn-1",
                provider_category="Food and Drink / Coffee Shop",
            )]

    fake = FakePlaidProvider()
    monkeypatch.setitem(provider_module._PROVIDER_MAP, "plaid", fake)

    link_response = await client.post("/api/v1/expense-syncs/plaid/link-token", headers=auth_headers)
    assert link_response.status_code == 200
    assert link_response.json()["data"]["link_token"] == "link-sandbox-test"

    exchange_response = await client.post(
        "/api/v1/expense-syncs/plaid/exchange",
        headers=auth_headers,
        json={"public_token": "public-sandbox-test"},
    )
    assert exchange_response.status_code == 200
    connections = exchange_response.json()["data"]["connections"]
    assert len(connections) == 1
    connection = connections[0]
    assert connection["provider"] == "plaid"
    assert connection["external_account_id"] == "acc-card-1"
    assert connection["provider_item_id"] == "item-sandbox-test"
    assert "access_token" not in connection

    sync_response = await client.post(
        f"/api/v1/expense-syncs/connections/{connection['id']}/sync",
        headers=auth_headers,
        json={"transactions": None},
    )
    assert sync_response.status_code == 200
    batch = sync_response.json()["data"]["batch"]
    assert batch["source"] == "sync:plaid"
    assert batch["rows"][0]["merchant"] == "Plaid Coffee"
