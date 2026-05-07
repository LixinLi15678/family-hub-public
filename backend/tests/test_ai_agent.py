"""
Tests for the AI agent endpoints.

These tests cover:
- Memory CRUD (no LLM call needed).
- Confirmation-first expense creation via /ai-agent/confirm-expense.
- /ai-agent/chat returns 200 even when OPENROUTER_API_KEY is absent
  (graceful error message rather than 500).

Note: LLM calls are not mocked here — the chat endpoint gracefully handles
a missing API key by returning an informative reply rather than raising.
"""
import pytest
from httpx import AsyncClient


# ── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
async def auth_headers(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={
            "username": "aiuser",
            "email": "ai@example.com",
            "password": "testpassword123",
            "family_name": "AI Test Family",
        },
    )
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "ai@example.com", "password": "testpassword123"},
    )
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def category_id(client: AsyncClient, auth_headers: dict) -> int:
    resp = await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "餐饮", "type": "fixed"},
    )
    assert resp.status_code == 200
    return resp.json()["data"]["id"]


@pytest.fixture
async def currency_id(client: AsyncClient, auth_headers: dict) -> int:
    resp = await client.get("/api/v1/currencies", headers=auth_headers)
    currencies = resp.json()["data"]
    cny = next((c for c in currencies if c["code"] == "CNY"), None)
    return cny["id"] if cny else currencies[0]["id"]


# ── Memory tests ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_memories_empty(client: AsyncClient, auth_headers: dict):
    resp = await client.get("/api/v1/ai-agent/memories", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["data"] == []


# ── Chat tests ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_chat_missing_api_key_returns_graceful_reply(
    client: AsyncClient, auth_headers: dict
):
    """When OPENROUTER_API_KEY is not set the endpoint must NOT return 500."""
    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "你好"}]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    # Reply must be a non-empty string (graceful error message)
    assert isinstance(data["data"]["reply"], str)
    assert len(data["data"]["reply"]) > 0


@pytest.mark.asyncio
async def test_chat_requires_auth(client: AsyncClient):
    resp = await client.post(
        "/api/v1/ai-agent/chat",
        json={"messages": [{"role": "user", "content": "你好"}]},
    )
    assert resp.status_code == 401


# ── Confirm-expense tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_confirm_expense_creates_record(
    client: AsyncClient,
    auth_headers: dict,
    category_id: int,
    currency_id: int,
):
    """Confirming a valid proposal creates an expense record."""
    from datetime import date

    resp = await client.post(
        "/api/v1/ai-agent/confirm-expense",
        headers=auth_headers,
        json={
            "proposal": {
                "amount": 88.0,
                "currency_code": "CNY",
                "category_name": "餐饮",
                "description": "午饭",
                "expense_date": date.today().isoformat(),
                "is_big_expense": False,
                "split_only": False,
                "splits": None,
                "payer_user_id": None,
            }
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["success"] is True
    assert isinstance(data["data"]["expense_id"], int)


@pytest.mark.asyncio
async def test_confirm_expense_unknown_category_returns_422(
    client: AsyncClient, auth_headers: dict
):
    from datetime import date

    resp = await client.post(
        "/api/v1/ai-agent/confirm-expense",
        headers=auth_headers,
        json={
            "proposal": {
                "amount": 50.0,
                "currency_code": "CNY",
                "category_name": "不存在的分类XYZ",
                "description": None,
                "expense_date": date.today().isoformat(),
                "is_big_expense": False,
                "split_only": False,
                "splits": None,
                "payer_user_id": None,
            }
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_confirm_expense_requires_family(client: AsyncClient):
    """A user without a family cannot confirm an expense."""
    # Register user without joining a family
    await client.post(
        "/api/v1/auth/register",
        json={
            "username": "lonely",
            "email": "lonely@example.com",
            "password": "testpassword123",
        },
    )
    resp_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "lonely@example.com", "password": "testpassword123"},
    )
    token = resp_login.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    from datetime import date

    resp = await client.post(
        "/api/v1/ai-agent/confirm-expense",
        headers=headers,
        json={
            "proposal": {
                "amount": 10.0,
                "currency_code": "CNY",
                "category_name": "餐饮",
                "description": None,
                "expense_date": date.today().isoformat(),
                "is_big_expense": False,
                "split_only": False,
                "splits": None,
                "payer_user_id": None,
            }
        },
    )
    assert resp.status_code == 400

@pytest.mark.asyncio
async def test_chat_uses_agent_prompt_and_query_action(
    client: AsyncClient,
    auth_headers: dict,
    category_id: int,
    currency_id: int,
    monkeypatch,
):
    """The model receives the agent spec and can route flexible wording to a query action."""
    from datetime import date
    from app.services import openrouter_client

    # Seed two matching expenses and one unrelated expense through the normal API.
    for amount, description in [(68.0, "狼人杀门票"), (32.0, "狼人杀饮料"), (10.0, "早餐")]:
        resp = await client.post(
            "/api/v1/expenses",
            headers=auth_headers,
            json={
                "category_id": category_id,
                "amount": amount,
                "currency_id": currency_id,
                "description": description,
                "expense_date": str(date.today()),
            },
        )
        assert resp.status_code == 200, resp.text

    captured = {}

    async def fake_chat_completion(messages, model=None):
        captured["messages"] = messages
        assert messages[0]["role"] == "system"
        assert "Family Hub AI Agent Instructions" in messages[0]["content"]
        assert "query_expense_total" in messages[0]["content"]
        return (
            "我先帮你查一下狼人杀相关支出。\n"
            "<action>{\"type\":\"query_expense_total\",\"keyword\":\"狼人杀\","
            "\"start_date\":null,\"end_date\":null}</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_chat_completion)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "帮我查一下狼人杀一共花了多少钱"}]},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert "狼人杀" in data["reply"]
    assert "2 笔" in data["reply"]
    assert "100.00" in data["reply"]
    assert data["pending_action"] is None


@pytest.mark.asyncio
async def test_chat_query_action_without_keyword_asks_clarification(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """Invalid model actions are guarded instead of executing a vague query."""
    from app.services import openrouter_client

    async def fake_chat_completion(messages, model=None):
        return "<action>{\"type\":\"query_expense_total\",\"keyword\":\"\"}</action>"

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_chat_completion)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "帮我查一下花了多少钱"}]},
    )
    assert resp.status_code == 200, resp.text
    assert "想查哪一项" in resp.json()["data"]["reply"]
