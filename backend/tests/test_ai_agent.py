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
import json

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



@pytest.mark.asyncio
async def test_chat_query_trip_budgets_returns_category_breakdown(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """Trip budget questions should return per-category budgets, not only total stats."""
    from app.services import openrouter_client

    trip_resp = await client.post(
        "/api/v1/trips",
        headers=auth_headers,
        json={"name": "达拉斯世界杯", "destination": "达拉斯", "currency": "CNY"},
    )
    assert trip_resp.status_code == 200, trip_resp.text
    trip_id = trip_resp.json()["data"]["id"]

    for category, amount in [("住宿", 2000), ("交通", 1500), ("餐饮", 800)]:
        budget_resp = await client.post(
            f"/api/v1/trips/{trip_id}/budgets",
            headers=auth_headers,
            json={"category": category, "budget_amount": amount},
        )
        assert budget_resp.status_code == 200, budget_resp.text

    async def fake_llm(messages, model=None):
        return (
            "我来查这次旅行的分类预算。"
            "<action>"
            + json.dumps({"type": "query_trip_budgets", "trip_name": "达拉斯世界杯"})
            + "</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_llm)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "达拉斯世界杯的旅行预算是多少，每个分类预算又是多少？"}]},
    )
    assert resp.status_code == 200, resp.text
    reply = resp.json()["data"]["reply"]
    assert "旅行预算合计 4300.00" in reply
    assert "住宿：预算 2000.00" in reply
    assert "交通：预算 1500.00" in reply
    assert "餐饮：预算 800.00" in reply



@pytest.mark.asyncio
async def test_chat_invalid_action_json_returns_helpful_reply(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """Malformed model action JSON should not become a 500 or silent no-op."""
    from app.services import openrouter_client

    async def malformed_llm(messages, model=None):
        return "我准备操作。<action>{bad json</action>"

    monkeypatch.setattr(openrouter_client, "chat_completion", malformed_llm)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "帮我创建一个旅行"}]},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["pending_action"] is None
    assert "没能正确解析" in data["reply"]


@pytest.mark.asyncio
async def test_chat_multi_action_returns_pending_action(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """A model action array should be normalized into one confirmation-first multi_action."""
    from app.services import openrouter_client

    async def multi_llm(messages, model=None):
        return (
            "我会生成一个组合操作，请确认。"
            "<action>"
            + json.dumps([
                {"type": "create_trip", "name": "达拉斯世界杯", "destination": "达拉斯", "currency_code": "CNY"},
                {"type": "create_trip_budget", "trip_name": "达拉斯世界杯", "category": "住宿", "budget_amount": 2000},
                {"type": "create_todo", "title": "订达拉斯酒店", "description": None},
            ])
            + "</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", multi_llm)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "创建达拉斯世界杯旅行，加住宿预算，再提醒订酒店"}]},
    )
    assert resp.status_code == 200, resp.text
    action = resp.json()["data"]["pending_action"]
    assert action["type"] == "multi_action"
    assert len(action["payload"]["steps"]) == 3
    assert action["payload"]["steps"][0]["type"] == "create_trip"


@pytest.mark.asyncio
async def test_confirm_multi_action_creates_trip_budget_and_todo(
    client: AsyncClient,
    auth_headers: dict,
):
    """Confirmed multi_action should execute steps sequentially and bind budgets to the created trip."""
    action = {
        "type": "multi_action",
        "summary": "组合操作测试",
        "payload": {
            "steps": [
                {
                    "type": "create_trip",
                    "summary": "添加旅行：达拉斯世界杯",
                    "payload": {"name": "达拉斯世界杯", "destination": "达拉斯", "currency_code": "CNY"},
                },
                {
                    "type": "create_trip_budget",
                    "summary": "添加旅行预算：住宿",
                    "payload": {"category": "住宿", "budget_amount": 2000},
                },
                {
                    "type": "create_todo",
                    "summary": "添加待办：订达拉斯酒店",
                    "payload": {"title": "订达拉斯酒店", "description": None},
                },
            ]
        },
    }

    resp = await client.post(
        "/api/v1/ai-agent/confirm-action",
        headers=auth_headers,
        json={"action": action},
    )
    assert resp.status_code == 201, resp.text
    assert "组合操作已完成" in resp.json()["data"]["message"]

    trips = await client.get("/api/v1/trips", headers=auth_headers)
    assert trips.status_code == 200, trips.text
    trip = next(t for t in trips.json()["data"] if t["name"] == "达拉斯世界杯")

    budgets = await client.get(f"/api/v1/trips/{trip['id']}/budgets", headers=auth_headers)
    assert budgets.status_code == 200, budgets.text
    assert any(b["category"] == "住宿" and b["budget_amount"] == 2000 for b in budgets.json()["data"])

    todos = await client.get("/api/v1/todos", headers=auth_headers)
    assert todos.status_code == 200, todos.text
    assert any(t["title"] == "订达拉斯酒店" for t in todos.json()["data"])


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

@pytest.mark.asyncio
async def test_chat_create_todo_action_can_be_confirmed(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """The agent can propose a todo write action, then backend executes it after confirmation."""
    from app.services import openrouter_client

    async def fake_chat_completion(messages, model=None):
        assert "create_todo" in messages[0]["content"]
        return (
            "我理解为添加一个待办：买牛奶。请确认。\n"
            "<action>{\"type\":\"create_todo\",\"title\":\"买牛奶\","
            "\"description\":null,\"assigned_to\":null,\"due_date\":null}</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_chat_completion)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "帮我加个待办：买牛奶"}]},
    )
    assert resp.status_code == 200, resp.text
    action = resp.json()["data"]["pending_action"]
    assert action["type"] == "create_todo"
    assert action["payload"]["title"] == "买牛奶"

    confirm = await client.post(
        "/api/v1/ai-agent/confirm-action",
        headers=auth_headers,
        json={"action": action},
    )
    assert confirm.status_code == 201, confirm.text
    assert confirm.json()["data"]["message"] == "待办已创建"

    todos = await client.get("/api/v1/todos", headers=auth_headers)
    assert todos.status_code == 200
    assert any(t["title"] == "买牛奶" for t in todos.json()["data"])


@pytest.mark.asyncio
async def test_confirm_action_create_product_and_trip_budget(
    client: AsyncClient,
    auth_headers: dict,
):
    """Generic confirm-action supports product creation, trip creation, and trip budget creation."""
    product_action = {
        "type": "create_product",
        "summary": "上架商品：奶茶券（50 钻石）",
        "payload": {
            "name": "奶茶券",
            "description": "兑换一杯奶茶",
            "points_price": 50,
            "stock": 3,
            "image_url": None,
        },
    }
    product_resp = await client.post(
        "/api/v1/ai-agent/confirm-action",
        headers=auth_headers,
        json={"action": product_action},
    )
    assert product_resp.status_code == 201, product_resp.text
    assert product_resp.json()["data"]["message"] == "商品已上架"

    trip_action = {
        "type": "create_trip",
        "summary": "添加旅行：东京旅行",
        "payload": {
            "name": "东京旅行",
            "destination": "东京",
            "start_date": None,
            "end_date": None,
            "total_budget": None,
            "currency_code": "CNY",
        },
    }
    trip_resp = await client.post(
        "/api/v1/ai-agent/confirm-action",
        headers=auth_headers,
        json={"action": trip_action},
    )
    assert trip_resp.status_code == 201, trip_resp.text
    trip_id = trip_resp.json()["data"]["id"]

    budget_action = {
        "type": "create_trip_budget",
        "summary": "添加旅行预算：东京旅行 / 交通 / 1000",
        "payload": {
            "trip_id": trip_id,
            "trip_name": None,
            "category": "交通",
            "budget_amount": 1000,
        },
    }
    budget_resp = await client.post(
        "/api/v1/ai-agent/confirm-action",
        headers=auth_headers,
        json={"action": budget_action},
    )
    assert budget_resp.status_code == 201, budget_resp.text
    assert budget_resp.json()["data"]["message"] == "旅行预算已添加"

@pytest.mark.asyncio
async def test_chat_simple_expense_uses_structured_llm_action(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """Simple expense sentences should use structured model actions, not backend regex semantics."""
    from datetime import date, timedelta
    from app.services import openrouter_client

    resp_cat = await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "交通", "type": "fixed"},
    )
    assert resp_cat.status_code == 200, resp_cat.text

    async def fake_llm(messages, model=None):
        return (
            "已生成可编辑支出卡片。"
            "<action>"
            + json.dumps({
                "type": "create_expense",
                "amount": 10,
                "currency_code": "CNY",
                "category_name": "交通",
                "description": "坐地铁",
                "expense_date": (date.today() - timedelta(days=1)).isoformat(),
                "payer_user_id": None,
                "split_only": False,
            })
            + "</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_llm)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "昨天坐地铁花了10块钱"}]},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    action = data["pending_action"]
    assert action["type"] == "create_expense"
    assert action["payload"]["amount"] == 10.0
    assert action["payload"]["category_name"] == "交通"
    assert action["payload"]["expense_date"] == (date.today() - timedelta(days=1)).isoformat()
    assert action["payload"]["payer_user_id"] is None
    assert action["payload"]["split_only"] is False

@pytest.mark.asyncio
async def test_chat_route_returns_graceful_timeout(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """Slow model/provider calls should not surface as nginx 504s."""
    import asyncio
    from app.routers import ai as ai_router

    async def always_timeout(coro, timeout):
        coro.close()
        raise asyncio.TimeoutError()

    monkeypatch.setattr(ai_router.asyncio, "wait_for", always_timeout)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "帮我做一个复杂记账"}]},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["pending_action"] is None
    assert "超时" in data["reply"]

@pytest.mark.asyncio
async def test_chat_multiple_expenses_uses_structured_llm_batch_action(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """Multi-expense inputs should use structured model batch actions, not backend regex fast paths."""
    from datetime import date, timedelta
    from app.services import openrouter_client

    for name in ["交通", "奶茶小吃", "外食"]:
        resp_cat = await client.post(
            "/api/v1/expenses/categories",
            headers=auth_headers,
            json={"name": name, "type": "fixed"},
        )
        assert resp_cat.status_code == 200, resp_cat.text

    async def fake_llm(messages, model=None):
        return (
            "已生成多笔可编辑支出卡片。"
            "<action>"
            + json.dumps({
                "type": "create_expenses",
                "expenses": [
                    {
                        "amount": 10,
                        "currency_code": "CNY",
                        "category_name": "交通",
                        "description": "坐地铁",
                        "expense_date": (date.today() - timedelta(days=1)).isoformat(),
                        "payer_user_id": None,
                        "split_only": False,
                    },
                    {
                        "amount": 20,
                        "currency_code": "CNY",
                        "category_name": "奶茶小吃",
                        "description": "喝咖啡",
                        "expense_date": date.today().isoformat(),
                        "payer_user_id": None,
                        "split_only": False,
                    },
                ],
            })
            + "</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_llm)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "昨天坐地铁花了10块钱，今天喝咖啡花了20元"}]},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    action = data["pending_action"]
    assert action["type"] == "create_expenses"
    expenses = action["payload"]["expenses"]
    assert len(expenses) == 2
    assert expenses[0]["amount"] == 10.0
    assert expenses[0]["category_name"] == "交通"
    assert expenses[0]["description"] == "坐地铁"
    assert expenses[0]["expense_date"] == (date.today() - timedelta(days=1)).isoformat()
    assert expenses[1]["amount"] == 20.0
    assert expenses[1]["category_name"] == "奶茶小吃"
    assert expenses[1]["description"] == "喝咖啡"

    confirm = await client.post(
        "/api/v1/ai-agent/confirm-action",
        headers=auth_headers,
        json={"action": action},
    )
    assert confirm.status_code == 201, confirm.text
    assert confirm.json()["data"]["message"] == "已记录 2 笔支出"


@pytest.mark.asyncio
async def test_chat_multi_action_expenses_becomes_editable_batch_card(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """Expense-only multi_action should be normalized to create_expenses for the rich editor."""
    from datetime import date
    from app.services import openrouter_client

    await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "娱乐", "type": "fixed"},
    )

    async def fake_llm(messages, model=None):
        return (
            "已生成可编辑操作卡片，请确认。"
            "<action>"
            + json.dumps({
                "type": "multi_action",
                "steps": [
                    {
                        "type": "create_expense",
                        "amount": 1,
                        "currency_code": "CNY",
                        "category_name": "娱乐",
                        "description": "狼人杀 5.4",
                        "expense_date": date.today().isoformat(),
                        "split_only": False,
                    },
                    {
                        "type": "create_expense",
                        "amount": 1,
                        "currency_code": "CNY",
                        "category_name": "娱乐",
                        "description": "狼人杀 5.10",
                        "expense_date": date.today().isoformat(),
                        "split_only": False,
                    },
                ],
            })
            + "</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_llm)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "5.4 和 5.10 各有一笔 1 块狼人杀"}]},
    )
    assert resp.status_code == 200, resp.text
    action = resp.json()["data"]["pending_action"]
    assert action["type"] == "create_expenses"
    assert len(action["payload"]["expenses"]) == 2
    assert action["payload"].get("steps") is None


@pytest.mark.asyncio
async def test_confirm_batch_expenses_ignores_malformed_non_split_rows(
    client: AsyncClient,
    auth_headers: dict,
):
    """AI batch proposals must not 500 when a normal expense carries incomplete split JSON."""
    from datetime import date

    resp_cat = await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "娱乐", "type": "fixed"},
    )
    assert resp_cat.status_code == 200, resp_cat.text

    action = {
        "type": "create_expenses",
        "summary": "批量记录 1 笔支出",
        "payload": {
            "expenses": [
                {
                    "amount": 5.4,
                    "currency_code": "USD",
                    "category_name": "娱乐",
                    "description": "狼人杀",
                    "expense_date": date.today().isoformat(),
                    "is_big_expense": False,
                    "split_only": False,
                    "splits": [{"user_id": 1}],
                    "payer_user_id": None,
                }
            ]
        },
    }

    resp = await client.post("/api/v1/ai-agent/confirm-action", headers=auth_headers, json={"action": action})
    assert resp.status_code == 201, resp.text
    assert resp.json()["data"]["message"] == "已记录 1 笔支出"


@pytest.mark.asyncio
async def test_confirm_split_only_infers_equal_shares_when_amounts_missing(
    client: AsyncClient,
    auth_headers: dict,
    db_session,
):
    """AI proposals for “均摊/AA” may include participants only; backend should split equally."""
    from datetime import date
    from sqlalchemy import select
    from app.models.user import User
    from app.models.expense import Expense, ExpenseSplit
    from app.utils.security import get_password_hash

    current_user = await db_session.scalar(select(User).where(User.email == "ai@example.com"))
    other_user = User(
        username="splitmate",
        email="splitmate@example.com",
        password_hash=get_password_hash("testpassword123"),
        family_id=current_user.family_id,
        role="member",
    )
    db_session.add(other_user)
    await db_session.flush()

    resp_cat = await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "娱乐", "type": "fixed"},
    )
    assert resp_cat.status_code == 200, resp_cat.text

    action = {
        "type": "create_expense",
        "summary": "狼人杀均摊",
        "payload": {
            "amount": 5.4,
            "currency_code": "USD",
            "category_name": "娱乐",
            "description": "狼人杀",
            "expense_date": date.today().isoformat(),
            "is_big_expense": False,
            "split_only": True,
            "splits": [{"user_id": current_user.id}, {"user_id": other_user.id}],
            "payer_user_id": None,
        },
    }

    resp = await client.post("/api/v1/ai-agent/confirm-action", headers=auth_headers, json={"action": action})
    assert resp.status_code == 201, resp.text
    source_id = resp.json()["data"]["id"]

    split_rows = (
        await db_session.execute(
            select(ExpenseSplit).where(ExpenseSplit.expense_id == source_id).order_by(ExpenseSplit.user_id)
        )
    ).scalars().all()
    assert [float(row.share_amount) for row in split_rows] == [2.7, 2.7]

    allocations = (
        await db_session.execute(
            select(Expense).where(Expense.allocation_source_id == source_id).order_by(Expense.user_id)
        )
    ).scalars().all()
    assert len(allocations) == 2
    assert [float(row.amount) for row in allocations] == [2.7, 2.7]


@pytest.mark.asyncio
async def test_chat_split_expense_action_infers_equal_shares_for_normal_expense_card(
    client: AsyncClient,
    auth_headers: dict,
    db_session,
    monkeypatch,
):
    """The confirmation card should already contain editable equal split amounts."""
    from datetime import date
    from sqlalchemy import select
    from app.models.user import User
    from app.services import openrouter_client
    from app.utils.security import get_password_hash

    current_user = await db_session.scalar(select(User).where(User.email == "ai@example.com"))
    other_user = User(
        username="cardmate",
        email="cardmate@example.com",
        password_hash=get_password_hash("testpassword123"),
        family_id=current_user.family_id,
        role="member",
    )
    db_session.add(other_user)
    await db_session.flush()

    await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "娱乐", "type": "fixed"},
    )

    async def fake_llm(messages, model=None):
        return (
            "我理解为一笔均摊支出，请确认。"
            "<action>"
            + json.dumps({
                "type": "create_expense",
                "amount": 5.4,
                "currency_code": "USD",
                "category_name": "娱乐",
                "description": "狼人杀",
                "expense_date": date.today().isoformat(),
                "is_big_expense": False,
                "split_only": False,
                "splits": [{"user_id": current_user.id}, {"user_id": other_user.id}],
                "payer_user_id": None,
            })
            + "</action>"
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", fake_llm)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "今天狼人杀 5.4 美元，我和 cardmate 均摊"}]},
    )
    assert resp.status_code == 200, resp.text
    action = resp.json()["data"]["pending_action"]
    assert action["type"] == "create_expense"
    assert action["payload"]["split_only"] is False
    assert [row["share_amount"] for row in action["payload"]["splits"]] == [2.7, 2.7]


@pytest.mark.asyncio
async def test_confirm_split_only_requires_complete_splits(
    client: AsyncClient,
    auth_headers: dict,
):
    """Malformed split-only proposals should return 422, not a backend traceback."""
    from datetime import date

    resp_cat = await client.post(
        "/api/v1/expenses/categories",
        headers=auth_headers,
        json={"name": "娱乐", "type": "fixed"},
    )
    assert resp_cat.status_code == 200, resp_cat.text

    action = {
        "type": "create_expense",
        "summary": "仅分摊结算",
        "payload": {
            "amount": 5.4,
            "currency_code": "USD",
            "category_name": "娱乐",
            "description": "狼人杀",
            "expense_date": date.today().isoformat(),
            "is_big_expense": False,
            "split_only": True,
            "splits": [{"share_amount": 5.4}],
            "payer_user_id": None,
        },
    }

    resp = await client.post("/api/v1/ai-agent/confirm-action", headers=auth_headers, json={"action": action})
    assert resp.status_code == 422, resp.text
    assert "分摊信息不完整" in resp.text


@pytest.mark.asyncio
async def test_confirm_expense_empty_category_returns_422_not_500(
    client: AsyncClient,
    auth_headers: dict,
):
    from datetime import date

    action = {
        "type": "create_expense",
        "summary": "缺少分类",
        "payload": {
            "amount": 1,
            "currency_code": "CNY",
            "category_name": "",
            "description": "分类缺失回归测试",
            "expense_date": date.today().isoformat(),
            "is_big_expense": False,
            "split_only": False,
            "splits": None,
            "payer_user_id": None,
        },
    }

    resp = await client.post("/api/v1/ai-agent/confirm-action", headers=auth_headers, json={"action": action})
    assert resp.status_code == 422, resp.text
    assert "支出分类不能为空" in resp.text


@pytest.mark.asyncio
async def test_claim_daily_login_reward_is_idempotent(
    client: AsyncClient,
    auth_headers: dict,
):
    action = {"type": "claim_daily_login_reward", "summary": "每日签到", "payload": {"amount": 10}}
    first = await client.post("/api/v1/ai-agent/confirm-action", headers=auth_headers, json={"action": action})
    assert first.status_code == 201, first.text
    assert "签到成功" in first.json()["data"]["message"]

    second = await client.post("/api/v1/ai-agent/confirm-action", headers=auth_headers, json={"action": action})
    assert second.status_code == 201, second.text
    assert second.json()["data"]["message"] == "今天已经签到过了"


@pytest.mark.asyncio
async def test_create_trip_expense_uses_trip_currency_without_lazy_load_crash(
    client: AsyncClient,
    auth_headers: dict,
):
    trip_resp = await client.post(
        "/api/v1/trips",
        headers=auth_headers,
        json={"name": "货币测试旅行", "destination": "测试", "currency": "CNY"},
    )
    assert trip_resp.status_code == 200, trip_resp.text
    trip_id = trip_resp.json()["data"]["id"]

    action = {
        "type": "create_trip_expense",
        "summary": "添加旅行支出",
        "payload": {"trip_id": trip_id, "amount": 123, "description": "测试支出"},
    }
    resp = await client.post("/api/v1/ai-agent/confirm-action", headers=auth_headers, json={"action": action})
    assert resp.status_code == 201, resp.text
    assert resp.json()["data"]["message"] == "旅行支出已添加"


@pytest.mark.asyncio
async def test_chat_multiple_action_blocks_merge_to_batch_expense_card(
    client: AsyncClient,
    auth_headers: dict,
    db_session,
    monkeypatch,
):
    """If a model emits two action blocks, keep one editable batch card."""
    from sqlalchemy import select
    from app.models.user import User
    from app.services import openrouter_client
    from app.utils.security import get_password_hash

    current_user = await db_session.scalar(select(User).where(User.email == "ai@example.com"))
    teresa = User(
        username="Teresa",
        email="teresa@example.com",
        password_hash=get_password_hash("testpassword123"),
        family_id=current_user.family_id,
        role="member",
    )
    db_session.add(teresa)
    await db_session.flush()

    async def multi_block_reply(messages, model=None):
        return (
            "我理解为两笔支出，请确认。"
            '<action>{"type":"create_expenses","expenses":[{"amount":1,"currency_code":"CNY","category_name":"娱乐","description":"狼人杀","expense_date":"2026-05-04","split_only":false,"splits":[{"username":"Teresa"}]}]}</action>'
            '<action>{"type":"create_expenses","expenses":[{"amount":1,"currency_code":"CNY","category_name":"娱乐","description":"狼人杀","expense_date":"2026-05-10","split_only":false,"splits":[{"username":"Teresa"}]}]}</action>'
        )

    monkeypatch.setattr(openrouter_client, "chat_completion", multi_block_reply)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "5.4 5.10各有一笔1块狼人杀支出，均摊只有Teresa"}]},
    )
    assert resp.status_code == 200, resp.text
    action = resp.json()["data"]["pending_action"]
    assert action["type"] == "create_expenses"
    assert len(action["payload"]["expenses"]) == 2
    assert all(item["split_only"] is False for item in action["payload"]["expenses"])
    assert all(item["splits"][0]["user_id"] == teresa.id for item in action["payload"]["expenses"])
    assert all(item["splits"][0]["share_amount"] == 1 for item in action["payload"]["expenses"])


@pytest.mark.asyncio
async def test_chat_empty_model_reply_returns_graceful_message(
    client: AsyncClient,
    auth_headers: dict,
    monkeypatch,
):
    """A model/provider empty content response should not crash /ai-agent/chat."""
    from app.services import openrouter_client

    async def empty_reply(messages, model=None):
        return None

    monkeypatch.setattr(openrouter_client, "chat_completion", empty_reply)

    resp = await client.post(
        "/api/v1/ai-agent/chat",
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "帮我复杂记账"}]},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["pending_action"] is None
    assert "没有返回有效内容" in data["reply"]
