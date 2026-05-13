"""
AI agent business logic.

Responsibilities:
- Build system prompt from current DB context (categories, members, memories).
- Call OpenRouter via openrouter_client.
- Parse <action>...</action> blocks from LLM responses.
- Persist memories immediately when the LLM requests it.
- Return structured action proposals for confirmation-first writes.
"""
import json
import logging
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_memory import AiMemory
from app.models.expense import Expense, ExpenseCategory, ExpenseSplit, Income
from app.models.user import User
from app.models.currency import Currency
from app.models.todo import Todo
from app.models.shopping import ShoppingItem, ShoppingList, Store
from app.models.family import Family
from app.models.chore import Chore, ChoreCompletion, PointProduct, Purchase, PointTransaction
from app.models.trip import Trip, TripBudget, TripExpense
from app.schemas.ai import AgentActionProposal, ChatMessage, ChatResponse, ExpenseProposal, MemoryResponse
from app.config import settings
from app.services import openrouter_client
from app.services.exchange_rate_service import convert_to_usd, get_usd_rate_map_for_date
from app.utils.cache import invalidate_family_expense_cache

logger = logging.getLogger(__name__)

_ACTION_RE = re.compile(r"<action>\s*(.*?)\s*</action>", re.DOTALL)

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "family_hub_agent.md"
DEFAULT_AGENT_NAME = "糯米团子饲养员"


@lru_cache(maxsize=1)
def _load_agent_instructions() -> str:
    """Load the maintainable markdown instruction document sent to the model."""
    try:
        return _PROMPT_PATH.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Could not load AI agent instructions from %s", _PROMPT_PATH)
        return "你是 Family Hub 的家庭操作代理。写操作必须先确认。"


_CONTEXT_PROMPT_TEMPLATE = """\
今天的日期:{today}

# Public release comment: see implementation details.
{current_user}

# Public release comment: see implementation details.
{agent_name}

# Public release comment: see implementation details.
{members}

# Public release comment: see implementation details.
{categories}

# Public release comment: see implementation details.
{products}

# Public release comment: see implementation details.
{trips}

# Public release comment: see implementation details.
{memories}

请结合上面的家庭上下文和系统说明决定是否输出动作块。
"""


def _role_label(role: str) -> str:
    return {"super_admin": "超级管理员", "admin": "管理员"}.get(role, "成员")


def _build_system_prompt(
    today: str,
    members: list[dict],
    categories: list[str],
    memories: list[str],
    current_user: Optional[dict] = None,
    products: Optional[list[dict]] = None,
    trips: Optional[list[dict]] = None,
    agent_name: str = DEFAULT_AGENT_NAME,
) -> str:
    members_text = "\n".join(
        f"- {m['username']}(ID: {m['id']},角色: {_role_label(m.get('role', 'member'))})"
        for m in members
    ) or "(暂无家庭成员)"

    categories_text = "\n".join(f"- {c}" for c in categories) or "(暂无分类)"
    current_role = current_user.get("role", "member") if current_user else "member"
    current_user_text = (
        f"- {current_user['username']}(ID: {current_user['id']},角色: {_role_label(current_role)})"
        if current_user
        else "(未知,默认使用当前登录用户)"
    )

    memories_text = "\n".join(f"- {m}" for m in memories) or "(暂无记忆)"
    products_text = "\n".join(
        f"- {p['name']}(ID: {p['id']},{p['points_price']} 钻石,库存: {p['stock'] if p['stock'] is not None else '不限'})"
        for p in (products or [])
    ) or "(暂无商品)"
    trips_text = "\n".join(
        f"- {t['name']}(ID: {t['id']},目的地: {t.get('destination') or '未填写'})"
        for t in (trips or [])
    ) or "(暂无旅行)"

    context_prompt = _CONTEXT_PROMPT_TEMPLATE.format(
        today=today,
        current_user=current_user_text,
        agent_name=agent_name,
        members=members_text,
        categories=categories_text,
        products=products_text,
        trips=trips_text,
        memories=memories_text,
    )
    return f"你当前对这个用户显示的名字是:{agent_name}。请用这个名字自称;不要强行使用默认名。\n\n{_load_agent_instructions()}\n\n---\n\n# 当前 Family Hub 上下文\n\n{context_prompt}"


def _parse_action(content: str) -> tuple[str, Optional[dict]]:
    """Extract one structured action from the model reply.

    Preferred model output is a JSON object inside <action>...</action>.  The
    object may be a single action, {"actions": [...]}, or an array of actions;
    arrays are normalized to a backend multi_action.  Malformed action JSON is
    represented as an explicit invalid_action so the chat endpoint can recover
    with a helpful message instead of silently treating it as plain text.
    """
    matches = list(_ACTION_RE.finditer(content))
    if not matches:
        return content.strip(), None

    clean_reply = _ACTION_RE.sub("", content).strip()
    parsed_actions: list[dict] = []
    for match in matches:
        raw = match.group(1).strip()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.warning("AI returned malformed action JSON: %s", raw)
            return clean_reply, {"type": "invalid_action", "error": f"动作 JSON 格式无效:{exc.msg}"}

        if isinstance(parsed, list):
            parsed_actions.extend(item for item in parsed if isinstance(item, dict))
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("actions"), list):
            parsed_actions.extend(item for item in parsed.get("actions") if isinstance(item, dict))
            continue
        if isinstance(parsed, dict):
            parsed_actions.append(parsed)
            continue
        return clean_reply, {"type": "invalid_action", "error": "动作必须是 JSON 对象或对象数组"}

    if not parsed_actions:
        return clean_reply, {"type": "invalid_action", "error": "动作必须是 JSON 对象或对象数组"}
    if len(parsed_actions) == 1:
        return clean_reply, parsed_actions[0]

    # Some models occasionally emit multiple <action> blocks despite the prompt.
    # Preserve the user's intended editable batch card by merging expense blocks.
    if all(action.get("type") in {"create_expense", "create_expenses"} for action in parsed_actions):
        expenses: list[dict] = []
        for action in parsed_actions:
            if action.get("type") == "create_expense":
                expenses.append({k: v for k, v in action.items() if k != "type"})
            else:
                raw_expenses = action.get("expenses") or []
                if isinstance(raw_expenses, list):
                    expenses.extend(item for item in raw_expenses if isinstance(item, dict))
        if expenses:
            return clean_reply, {"type": "create_expenses", "expenses": expenses}
    return clean_reply, {"type": "multi_action", "steps": parsed_actions}


class AiAgentService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Memory helpers ──────────────────────────────────────────────────────

    async def get_memories(self, family_id: int) -> list[MemoryResponse]:
        result = await self._db.execute(
            select(AiMemory)
            .where(AiMemory.family_id == family_id)
            .order_by(AiMemory.created_at.desc())
        )
        return [MemoryResponse.model_validate(m) for m in result.scalars().all()]

    async def save_memory(self, family_id: int, created_by: int, content: str) -> AiMemory:
        memory = AiMemory(
            family_id=family_id,
            created_by=created_by,
            content=content,
        )
        self._db.add(memory)
        await self._db.flush()
        return memory

    # ── Context loaders ─────────────────────────────────────────────────────

    async def _load_categories(self, family_id: int) -> list[str]:
        result = await self._db.execute(
            select(ExpenseCategory.name)
            .where(ExpenseCategory.family_id == family_id)
            .order_by(ExpenseCategory.sort_order)
        )
        return [row[0] for row in result.all()]

    async def _load_members(self, family_id: int) -> list[dict]:
        result = await self._db.execute(
            select(User.id, User.username, User.role)
            .where(User.family_id == family_id)
        )
        return [{"id": row[0], "username": row[1], "role": row[2]} for row in result.all()]

    async def _load_memory_texts(self, family_id: int) -> list[str]:
        result = await self._db.execute(
            select(AiMemory.content)
            .where(AiMemory.family_id == family_id)
            .order_by(AiMemory.created_at.desc())
            .limit(settings.AI_AGENT_MEMORY_LIMIT)
        )
        return [row[0] for row in result.all()]

    async def _load_products(self, family_id: int) -> list[dict]:
        result = await self._db.execute(
            select(PointProduct.id, PointProduct.name, PointProduct.points_price, PointProduct.stock)
            .where(PointProduct.family_id == family_id, PointProduct.is_active == True)
            .order_by(PointProduct.created_at.desc())
            .limit(settings.AI_AGENT_CONTEXT_ITEM_LIMIT)
        )
        return [
            {"id": row[0], "name": row[1], "points_price": row[2], "stock": row[3]}
            for row in result.all()
        ]

    async def _load_trips(self, family_id: int) -> list[dict]:
        result = await self._db.execute(
            select(Trip.id, Trip.name, Trip.destination)
            .where(Trip.family_id == family_id)
            .order_by(Trip.created_at.desc())
            .limit(settings.AI_AGENT_CONTEXT_ITEM_LIMIT)
        )
        return [
            {"id": row[0], "name": row[1], "destination": row[2]}
            for row in result.all()
        ]

    def _expense_date_filters(self, start_date: Optional[str], end_date: Optional[str]) -> list:
        filters = []
        if start_date:
            try:
                filters.append(Expense.expense_date >= date.fromisoformat(start_date))
            except ValueError:
                logger.warning("Ignoring invalid AI expense query start_date: %s", start_date)
        if end_date:
            try:
                filters.append(Expense.expense_date <= date.fromisoformat(end_date))
            except ValueError:
                logger.warning("Ignoring invalid AI expense query end_date: %s", end_date)
        return filters

    async def _answer_expense_total_query(
        self,
        family_id: int,
        *,
        keyword: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Optional[ChatResponse]:
        keyword = (keyword or "").strip()
        if not keyword:
            return None

        pattern = f"%{keyword}%"
        rows = (
            await self._db.execute(
                select(Expense, ExpenseCategory.name, Currency.code)
                .join(ExpenseCategory, Expense.category_id == ExpenseCategory.id)
                .join(Currency, Expense.currency_id == Currency.id)
                .where(
                    Expense.family_id == family_id,
                    Expense.split_only == False,
                    Expense.allocation_source_id.is_(None),
                    or_(
                        Expense.description.ilike(pattern),
                        ExpenseCategory.name.ilike(pattern),
                    ),
                    *self._expense_date_filters(start_date, end_date),
                )
                .order_by(Expense.expense_date.desc(), Expense.id.desc())
            )
        ).all()

        if not rows:
            return ChatResponse(reply=f"我查了一下，暂时没有找到和“{keyword}”相关的支出记录。")

        by_currency: dict[str, float] = {}
        total_usd = 0.0
        rate_cache: dict[date, dict[int, float]] = {}
        for expense, _category, currency_code in rows:
            amount = float(expense.amount or 0)
            by_currency[currency_code] = by_currency.get(currency_code, 0.0) + amount
            total_usd += await convert_to_usd(
                self._db,
                amount,
                int(expense.currency_id),
                expense.expense_date,
                rate_cache,
            )

        cny_id = await self._db.scalar(select(Currency.id).where(Currency.code == "CNY"))
        total_cny: Optional[float] = None
        if cny_id:
            cny_rates = await get_usd_rate_map_for_date(self._db, date.today(), currency_ids=[int(cny_id)], cache=rate_cache)
            cny_rate = float(cny_rates.get(int(cny_id), 0) or 0)
            if cny_rate > 0:
                total_cny = total_usd * cny_rate

        original_parts = "，".join(f"{code} {amount:.2f}" for code, amount in sorted(by_currency.items()))
        recent = "\n".join(
            f"- {expense.expense_date.isoformat()} {category} {code} {float(expense.amount):.2f}"
            + (f"（{expense.description}）" if expense.description else "")
            for expense, category, code in rows[:5]
        )
        cny_text = f"，约合 CNY {total_cny:.2f}" if total_cny is not None else ""
        reply = (
            f"我查到“{keyword}”相关支出共 {len(rows)} 笔：{original_parts}{cny_text}。\n"
            f"最近记录：\n{recent}"
        )
        return ChatResponse(reply=reply)

    # ── Main chat ────────────────────────────────────────────────────────────

    async def process_chat(
        self,
        current_user: User,
        messages: list[ChatMessage],
    ) -> ChatResponse:
        agent_name = (current_user.ai_agent_name or DEFAULT_AGENT_NAME).strip() or DEFAULT_AGENT_NAME
        if not current_user.family_id:
            return ChatResponse(reply=f"请先加入或创建一个家庭,才能使用{agent_name}哦~")

        family_id = current_user.family_id
        today = date.today().isoformat()

        categories, members, memory_texts, products, trips = (
            await self._load_categories(family_id),
            await self._load_members(family_id),
            await self._load_memory_texts(family_id),
            await self._load_products(family_id),
            await self._load_trips(family_id),
        )

        latest_user_text = next((m.content for m in reversed(messages) if m.role == "user"), "")

        # Do not short-circuit normal AI understanding with broad regex/keyword
        # matchers. Those paths are brittle for compound requests (for example
        # travel budget + per-category questions) and can flatten the user's
        # actual intent. Keep deterministic parsing only for exact action block
        # extraction and confirmed execution; let the model choose read/write
        # actions from the full context.

        system_prompt = _build_system_prompt(
            today,
            members,
            categories,
            memory_texts,
            current_user={"id": current_user.id, "username": current_user.username, "role": current_user.role or "member"},
            products=products,
            trips=trips,
            agent_name=agent_name,
        )

        recent_messages = messages[-settings.AI_AGENT_CONTEXT_MESSAGE_LIMIT:]
        llm_messages: list[dict] = [{"role": "system", "content": system_prompt}]
        llm_messages += [{"role": m.role, "content": m.content} for m in recent_messages]

        try:
            raw_reply = await openrouter_client.chat_completion(llm_messages)
        except ValueError as exc:
            # API key not configured
            logger.error("OpenRouter key missing: %s", exc)
            return ChatResponse(reply="AI 服务尚未配置,请联系管理员设置 OPENROUTER_API_KEY。")
        except Exception as exc:
            logger.error("OpenRouter call failed: %s", exc)
            return ChatResponse(reply="AI 服务暂时不可用,请稍后再试~")

        if not isinstance(raw_reply, str) or not raw_reply.strip():
            logger.error("OpenRouter returned empty AI reply")
            return ChatResponse(reply="AI 模型这次没有返回有效内容,请稍后重试,或换一种更短的说法。")

        clean_reply, action = _parse_action(raw_reply)

        if action is None:
            return ChatResponse(reply=clean_reply)

        action_type = action.get("type")

        if action_type == "invalid_action":
            return ChatResponse(reply=(clean_reply + "\n" if clean_reply else "") + f"我没能正确解析这次操作:{action.get('error') or '动作格式无效'}。请换一种说法,或把复杂任务拆短一点。")

        action = self._resolve_split_usernames_in_action(action, members)
        action_type = action.get("type")

        if action_type == "save_memory":
            content = (action.get("content") or "").strip()
            if content:
                await self.save_memory(family_id, current_user.id, content)
                return ChatResponse(reply=clean_reply, memory_saved=True)
            return ChatResponse(reply=clean_reply)

        if action_type == "query_expense_total":
            keyword = str(action.get("keyword") or "").strip()
            if not keyword:
                return ChatResponse(reply=clean_reply or "你想查哪一项支出的总额?比如可以说:查一下狼人杀一共花了多少钱。")
            query_reply = await self._answer_expense_total_query(
                family_id,
                keyword=keyword,
                start_date=action.get("start_date"),
                end_date=action.get("end_date"),
            )
            return query_reply or ChatResponse(reply=clean_reply or f"我没能解析出“{keyword}”相关的支出查询。")

        read_reply = await self._execute_read_action(current_user, action)
        if read_reply is not None:
            return read_reply

        write_actions = {
            "multi_action",
            "create_expense", "create_expenses", "update_expense", "delete_expense", "settle_all_splits", "mark_split_paid",
            "create_income", "update_income", "delete_income",
            "create_todo", "update_todo", "delete_todo", "complete_todo",
            "create_shopping_list", "add_shopping_item", "check_shopping_item", "delete_shopping_item",
            "create_chore", "update_chore", "delete_chore", "complete_chore",
            "create_product", "update_product", "delete_product", "purchase_product", "use_purchase",
            "create_trip", "update_trip", "delete_trip", "create_trip_budget", "create_trip_expense", "split_trip_expenses",
            "generate_family_invite", "join_family",
            "update_profile", "claim_daily_login_reward",
            "refresh_exchange_rates",
            "remove_family_member", "update_member_role",
        }
        if action_type in write_actions:
            proposal = self._build_action_proposal(action, today)
            if proposal is None:
                return ChatResponse(reply=clean_reply or "这个操作还缺少关键信息,我需要你再补充一下。")
            return ChatResponse(reply=clean_reply, pending_action=proposal)

        return ChatResponse(reply=clean_reply)

    def _resolve_split_usernames_in_action(self, action: dict, members: list[dict]) -> dict:
        """Resolve model-emitted split usernames to user IDs before proposal building."""
        by_name = {
            str(member.get("username") or "").strip().lower(): int(member["id"])
            for member in members
            if member.get("id") is not None and member.get("username")
        }

        def normalize_splits(container: dict) -> None:
            splits = container.get("splits")
            if not isinstance(splits, list):
                return
            for split in splits:
                if not isinstance(split, dict) or split.get("user_id") not in (None, ""):
                    continue
                raw_name = split.get("username") or split.get("user_name") or split.get("member_name") or split.get("name")
                username = str(raw_name or "").strip().lower()
                if username and username in by_name:
                    split["user_id"] = by_name[username]

        def walk(node: dict) -> None:
            action_type = node.get("type")
            if action_type == "create_expense":
                normalize_splits(node)
            elif action_type == "create_expenses":
                for item in node.get("expenses") or []:
                    if isinstance(item, dict):
                        normalize_splits(item)
            elif action_type == "multi_action":
                for step in node.get("steps") or []:
                    if isinstance(step, dict):
                        walk(step)

        walk(action)
        return action

    def _normalize_action_splits_for_proposal(
        self,
        raw_splits: Optional[list[dict]],
        amount: float,
        *,
        split_only: bool,
    ) -> Optional[list[dict]]:
        """Make AI split proposals usable in the editable confirmation card.

        Models often understand "我和 X 均摊" but emit only participant IDs.
        Infer equal shares for both normal split expenses and split-only
        settlement records so the card can be confirmed immediately and still
        remain editable before execution.
        """
        if not raw_splits:
            return None
        if not isinstance(raw_splits, list):
            return None

        rows: list[dict] = []
        for entry in raw_splits:
            if not isinstance(entry, dict):
                continue
            user_id = entry.get("user_id")
            if user_id in (None, ""):
                continue
            try:
                row = {
                    "user_id": int(user_id),
                    "share_amount": entry.get("share_amount"),
                    "share_percentage": entry.get("share_percentage"),
                }
            except (TypeError, ValueError):
                continue
            rows.append(row)

        if not rows:
            return None

        missing = [row for row in rows if row.get("share_amount") in (None, "")]
        known_total = 0.0
        for row in rows:
            if row.get("share_amount") not in (None, ""):
                try:
                    row["share_amount"] = round(float(row["share_amount"]), 2)
                    known_total += float(row["share_amount"])
                except (TypeError, ValueError):
                    row["share_amount"] = None
                    missing.append(row)
        if missing:
            remaining = max(float(amount) - known_total, 0.0)
            share = round((remaining if remaining > 0 else float(amount)) / len(missing), 2)
            for row in missing:
                row["share_amount"] = share
        for row in rows:
            if row.get("share_percentage") in (None, "") and amount:
                row["share_percentage"] = round(float(row["share_amount"]) / float(amount) * 100, 2)

        return rows

    def _build_action_proposal(self, action: dict, today: str) -> Optional[AgentActionProposal]:
        action_type = action.get("type")
        try:
            if action_type == "multi_action":
                raw_steps = action.get("steps") or []
                if not isinstance(raw_steps, list) or not raw_steps:
                    return None
                step_proposals = []
                for index, step in enumerate(raw_steps, start=1):
                    if not isinstance(step, dict):
                        return None
                    child = self._build_action_proposal(step, today)
                    if child is None:
                        return None
                    step_proposals.append({
                        "type": child.type,
                        "summary": child.summary,
                        "payload": child.payload,
                    })
                # If the model emitted a multi_action that is only expense creation,
                # present it as the richer batch-expense editor instead of a generic
                # [object Object] steps field. This keeps AI accounting confirmations editable.
                if all(step["type"] == "create_expense" for step in step_proposals):
                    expenses = [step["payload"] for step in step_proposals]
                    total = sum(float(item.get("amount") or 0) for item in expenses)
                    return AgentActionProposal(
                        type="create_expenses",
                        summary=f"批量记录 {len(expenses)} 笔支出，总金额约 {total:.2f}（逐笔确认后执行）",
                        payload={"expenses": expenses},
                    )
                summary = "组合操作：" + ";".join(f"{i}. {step['summary']}" for i, step in enumerate(step_proposals, start=1))
                return AgentActionProposal(type="multi_action", summary=summary, payload={"steps": step_proposals})

            if action_type == "create_expense":
                amount = float(action["amount"])
                split_only = bool(action.get("split_only", False))
                payload = ExpenseProposal(
                    amount=amount,
                    currency_code=str(action.get("currency_code") or "CNY"),
                    category_name=str(action.get("category_name") or ""),
                    description=action.get("description"),
                    expense_date=str(action.get("expense_date") or today),
                    is_big_expense=bool(action.get("is_big_expense", False)),
                    split_only=split_only,
                    splits=self._normalize_action_splits_for_proposal(action.get("splits"), amount, split_only=split_only),
                    payer_user_id=action.get("payer_user_id"),
                ).model_dump()
                summary = f"记录支出:{payload['currency_code']} {payload['amount']},分类 {payload['category_name']}"
                return AgentActionProposal(type="create_expense", summary=summary, payload=payload)

            if action_type == "create_expenses":
                raw_expenses = action.get("expenses") or []
                if not isinstance(raw_expenses, list) or not raw_expenses:
                    return None
                expenses = []
                for item in raw_expenses:
                    if not isinstance(item, dict):
                        return None
                    amount = float(item["amount"])
                    split_only = bool(item.get("split_only", False))
                    expenses.append(ExpenseProposal(
                        amount=amount,
                        currency_code=str(item.get("currency_code") or action.get("currency_code") or "CNY"),
                        category_name=str(item.get("category_name") or ""),
                        description=item.get("description"),
                        expense_date=str(item.get("expense_date") or action.get("expense_date") or today),
                        is_big_expense=bool(item.get("is_big_expense", False)),
                        split_only=split_only,
                        splits=self._normalize_action_splits_for_proposal(item.get("splits"), amount, split_only=split_only),
                        payer_user_id=item.get("payer_user_id"),
                    ).model_dump())
                total = sum(float(item["amount"]) for item in expenses)
                summary = f"批量记录 {len(expenses)} 笔支出,总金额约 {total:.2f}(逐笔确认后执行)"
                return AgentActionProposal(type="create_expenses", summary=summary, payload={"expenses": expenses})

            if action_type == "create_todo":
                title = str(action.get("title") or "").strip()
                if not title:
                    return None
                payload = {
                    "title": title,
                    "description": action.get("description"),
                    "assigned_to": action.get("assigned_to"),
                    "due_date": action.get("due_date"),
                }
                return AgentActionProposal(type="create_todo", summary=f"添加待办:{title}", payload=payload)

            if action_type == "create_product":
                name = str(action.get("name") or "").strip()
                points_price = int(action.get("points_price") or 0)
                if not name or points_price <= 0:
                    return None
                payload = {
                    "name": name,
                    "description": action.get("description"),
                    "points_price": points_price,
                    "stock": action.get("stock"),
                    "image_url": action.get("image_url"),
                }
                return AgentActionProposal(type="create_product", summary=f"上架商品:{name}({points_price} 钻石)", payload=payload)

            if action_type == "purchase_product":
                product_id = action.get("product_id")
                product_name = str(action.get("product_name") or "").strip() or None
                if not product_id and not product_name:
                    return None
                payload = {"product_id": product_id, "product_name": product_name}
                target = product_name or f"ID {product_id}"
                return AgentActionProposal(type="purchase_product", summary=f"购买商品:{target}", payload=payload)

            if action_type == "create_trip":
                name = str(action.get("name") or "").strip()
                if not name:
                    return None
                payload = {
                    "name": name,
                    "destination": action.get("destination"),
                    "start_date": action.get("start_date"),
                    "end_date": action.get("end_date"),
                    "total_budget": action.get("total_budget"),
                    "currency_code": action.get("currency_code") or "CNY",
                }
                return AgentActionProposal(type="create_trip", summary=f"添加旅行:{name}", payload=payload)

            if action_type == "create_trip_budget":
                category = str(action.get("category") or "").strip()
                amount = float(action.get("budget_amount") or 0)
                trip_id = action.get("trip_id")
                trip_name = str(action.get("trip_name") or "").strip() or None
                if not category or amount < 0 or (not trip_id and not trip_name):
                    return None
                payload = {
                    "trip_id": trip_id,
                    "trip_name": trip_name,
                    "category": category,
                    "budget_amount": amount,
                }
                return AgentActionProposal(type="create_trip_budget", summary=f"添加旅行预算:{trip_name or trip_id} / {category} / {amount}", payload=payload)

            if action_type == "remove_family_member":
                user_id = action.get("user_id")
                username = str(action.get("username") or "").strip() or None
                if not user_id and not username:
                    return None
                payload = {"user_id": user_id, "username": username}
                target = username or f"ID {user_id}"
                return AgentActionProposal(type="remove_family_member", summary=f"移除家庭成员:{target}", payload=payload)

            if action_type == "update_member_role":
                user_id = action.get("user_id")
                username = str(action.get("username") or "").strip() or None
                new_role = str(action.get("new_role") or "").strip()
                if (not user_id and not username) or new_role not in ("admin", "member"):
                    return None
                payload = {"user_id": user_id, "username": username, "new_role": new_role}
                target = username or f"ID {user_id}"
                role_label = "管理员" if new_role == "admin" else "普通成员"
                return AgentActionProposal(type="update_member_role", summary=f"将 {target} 设为{role_label}", payload=payload)

            generic_write_actions = {
                "update_expense": "编辑支出", "delete_expense": "删除支出", "settle_all_splits": "结算全部分摊", "mark_split_paid": "标记分摊已支付",
                "create_income": "新增收入", "update_income": "编辑收入", "delete_income": "删除收入",
                "update_todo": "编辑待办", "delete_todo": "删除待办", "complete_todo": "完成待办",
                "create_shopping_list": "创建购物清单", "add_shopping_item": "添加购物项", "check_shopping_item": "勾选/取消购物项", "delete_shopping_item": "删除购物项",
                "create_chore": "创建家务", "update_chore": "编辑家务", "delete_chore": "删除家务", "complete_chore": "完成家务",
                "update_product": "编辑商品", "delete_product": "下架商品", "use_purchase": "使用已购买商品",
                "update_trip": "编辑旅行", "delete_trip": "删除旅行", "create_trip_expense": "添加旅行支出", "split_trip_expenses": "旅行支出分摊",
                "generate_family_invite": "生成家庭邀请码", "join_family": "加入家庭",
                "update_profile": "修改个人资料", "claim_daily_login_reward": "每日签到",
                "refresh_exchange_rates": "刷新汇率",
            }
            if action_type in generic_write_actions:
                payload = {k: v for k, v in action.items() if k != "type"}
                target = payload.get("name") or payload.get("title") or payload.get("id") or payload.get("expense_id") or payload.get("todo_id") or payload.get("product_id") or payload.get("trip_id") or ""
                return AgentActionProposal(type=action_type, summary=f"{generic_write_actions[action_type]} {target}".strip(), payload=payload)
        except (TypeError, ValueError, KeyError) as exc:
            logger.warning("Could not parse AI action proposal: %s - %s", action, exc)
            return None
        return None

    # ── Expense execution ────────────────────────────────────────────────────

    async def _normalize_expense_splits(
        self,
        family_id: int,
        raw_splits: Optional[list[dict]],
        *,
        split_only: bool,
        amount: float,
    ) -> list[dict]:
        """Validate AI-proposed split rows without letting malformed model JSON crash writes.

        Older/model-generated proposals may include partial split objects such as
        `{user_id: 2}` without `share_amount`. For both normal split expenses and
        split-only settlement records, missing share amounts are inferred equally.
        Invalid rows on split-only records remain user-visible 422s because the
        split rows are the whole write.
        """
        if not raw_splits:
            if split_only:
                raise ValueError("仅分摊结算需要提供分摊成员和金额")
            return []

        valid_splits: list[dict] = []
        missing_share_rows: list[dict] = []
        known_total = 0.0
        for split_entry in raw_splits:
            if not isinstance(split_entry, dict):
                if split_only:
                    raise ValueError("分摊信息格式不正确")
                continue
            user_id = split_entry.get("user_id")
            share_amount = split_entry.get("share_amount")
            if user_id in (None, ""):
                if split_only:
                    raise ValueError("分摊信息不完整:缺少成员")
                continue
            if share_amount in (None, ""):
                try:
                    normalized = {
                        "user_id": int(user_id),
                        "share_amount": None,
                        "share_percentage": split_entry.get("share_percentage"),
                    }
                except (TypeError, ValueError):
                    if split_only:
                        raise ValueError("分摊信息不正确:成员无效")
                    continue
                missing_share_rows.append(normalized)
                valid_splits.append(normalized)
                continue
            try:
                normalized = {
                    "user_id": int(user_id),
                    "share_amount": float(share_amount),
                    "share_percentage": split_entry.get("share_percentage"),
                }
            except (TypeError, ValueError):
                if split_only:
                    raise ValueError("分摊信息不正确:成员或金额无效")
                continue
            if normalized["share_amount"] <= 0:
                if split_only:
                    raise ValueError("分摊金额必须大于 0")
                continue
            known_total += float(normalized["share_amount"])
            valid_splits.append(normalized)

        if missing_share_rows:
            remaining = max(float(amount) - known_total, 0.0)
            share = round((remaining if remaining > 0 else float(amount)) / len(missing_share_rows), 2)
            for row in missing_share_rows:
                row["share_amount"] = share
                if row.get("share_percentage") in (None, "") and amount:
                    row["share_percentage"] = round(share / float(amount) * 100, 2)

        if split_only and not valid_splits:
            raise ValueError("仅分摊结算需要至少一条有效分摊明细")

        if valid_splits:
            split_user_ids = {split["user_id"] for split in valid_splits}
            split_users_result = await self._db.execute(
                select(User.id).where(
                    User.id.in_(list(split_user_ids)),
                    User.family_id == family_id,
                )
            )
            valid_split_ids = {int(r[0]) for r in split_users_result.all()}
            invalid_split_ids = sorted(split_user_ids - valid_split_ids)
            if invalid_split_ids:
                raise ValueError(f"分摊成员不存在或不在家庭中: {invalid_split_ids}")

        return valid_splits

    async def execute_expense(
        self,
        current_user: User,
        proposal: ExpenseProposal,
    ) -> Expense:
        """
        Create an expense from a confirmed proposal.
        Reuses the same validation logic as the expense router.
        """
        from app.services.level_service import rebuild_expense_diamond_spends
        from app.services.split_allocation_service import sync_split_only_allocations

        if not current_user.family_id:
            raise ValueError("用户不在任何家庭中")

        family_id = current_user.family_id

        # Resolve category by name
        category_name = (proposal.category_name or "").strip()
        if not category_name:
            raise ValueError("支出分类不能为空")

        cat_result = await self._db.execute(
            select(ExpenseCategory).where(
                ExpenseCategory.family_id == family_id,
                ExpenseCategory.name == category_name,
            )
        )
        category = cat_result.scalar_one_or_none()
        if not category:
            # Fallback: pick the first partial match to avoid crashing on multiple fuzzy matches.
            logger.warning(
                "Category '%s' not found for family %s; attempting partial match",
                category_name,
                family_id,
            )
            cat_result2 = await self._db.execute(
                select(ExpenseCategory)
                .where(
                    ExpenseCategory.family_id == family_id,
                    ExpenseCategory.name.ilike(f"%{category_name}%"),
                )
                .order_by(ExpenseCategory.sort_order, ExpenseCategory.id)
                .limit(1)
            )
            category = cat_result2.scalars().first()
            if not category:
                raise ValueError(f"找不到支出分类:{category_name}")

        # Resolve currency by code
        cur_result = await self._db.execute(
            select(Currency).where(Currency.code == proposal.currency_code.upper())
        )
        currency = cur_result.scalar_one_or_none()
        if not currency:
            raise ValueError(f"不支持的货币代码:{proposal.currency_code}")

        is_big_expense = proposal.is_big_expense or bool(category.is_big_expense)

        # Resolve payer
        payer_id = current_user.id
        if proposal.payer_user_id and proposal.payer_user_id != current_user.id:
            payer_result = await self._db.execute(
                select(User).where(
                    User.id == proposal.payer_user_id,
                    User.family_id == family_id,
                )
            )
            payer = payer_result.scalar_one_or_none()
            if not payer:
                raise ValueError("付款人不存在或不在家庭中")
            payer_id = payer.id

        # Parse expense_date
        try:
            expense_date_parsed = date.fromisoformat(proposal.expense_date)
        except ValueError:
            expense_date_parsed = date.today()

        normalized_splits = await self._normalize_expense_splits(
            family_id,
            proposal.splits,
            split_only=bool(proposal.split_only),
            amount=float(proposal.amount),
        )

        expense = Expense(
            family_id=family_id,
            category_id=category.id,
            user_id=payer_id,
            amount=proposal.amount,
            currency_id=currency.id,
            description=proposal.description,
            expense_date=expense_date_parsed,
            is_big_expense=is_big_expense,
            split_only=proposal.split_only,
        )
        self._db.add(expense)
        await self._db.flush()

        # Add splits if provided
        if normalized_splits:
            for split_entry in normalized_splits:
                split = ExpenseSplit(
                    expense_id=expense.id,
                    user_id=split_entry["user_id"],
                    share_amount=split_entry["share_amount"],
                    share_percentage=split_entry.get("share_percentage"),
                )
                self._db.add(split)

        await self._db.flush()

        # Diamond spend rebuild (same as expense router)
        if not expense.split_only:
            await rebuild_expense_diamond_spends(self._db, expense)

        # Sync split-only allocations if applicable
        if expense.split_only and normalized_splits:
            await sync_split_only_allocations(self._db, int(expense.id))

        await invalidate_family_expense_cache(family_id)

        return expense

    # ── Generic action execution ───────────────────────────────────────────

    async def execute_agent_action(
        self,
        current_user: User,
        proposal: AgentActionProposal,
    ) -> tuple[Optional[int], str]:
        """Execute a confirmed generic AI action by reusing existing domain models."""
        if not current_user.family_id:
            raise ValueError("用户不在任何家庭中")

        action_type = proposal.type
        payload = proposal.payload or {}

        if action_type == "multi_action":
            return await self._execute_multi_action(current_user, payload)

        if action_type == "create_expense":
            expense = await self.execute_expense(current_user, ExpenseProposal(**payload))
            return int(expense.id), "支出已记录"
        if action_type == "create_expenses":
            raw_expenses = payload.get("expenses") or []
            if not isinstance(raw_expenses, list) or not raw_expenses:
                raise ValueError("批量支出不能为空")
            created_ids: list[int] = []
            for item in raw_expenses:
                expense = await self.execute_expense(current_user, ExpenseProposal(**item))
                created_ids.append(int(expense.id))
            return None, f"已记录 {len(created_ids)} 笔支出"
        if action_type == "create_todo":
            todo = await self._execute_create_todo(current_user, payload)
            return int(todo.id), "待办已创建"
        if action_type == "create_product":
            product = await self._execute_create_product(current_user, payload)
            return int(product.id), "商品已上架"
        if action_type == "purchase_product":
            purchase = await self._execute_purchase_product(current_user, payload)
            return int(purchase.id), "商品购买成功"
        if action_type == "create_trip":
            trip = await self._execute_create_trip(current_user, payload)
            return int(trip.id), "旅行已创建"
        if action_type == "create_trip_budget":
            budget = await self._execute_create_trip_budget(current_user, payload)
            return int(budget.id), "旅行预算已添加"

        action_map = {
            "update_expense": self._execute_update_expense,
            "delete_expense": self._execute_delete_expense,
            "settle_all_splits": self._execute_settle_all_splits,
            "mark_split_paid": self._execute_mark_split_paid,
            "create_income": self._execute_create_income,
            "update_income": self._execute_update_income,
            "delete_income": self._execute_delete_income,
            "update_todo": self._execute_update_todo,
            "delete_todo": self._execute_delete_todo,
            "complete_todo": self._execute_complete_todo,
            "create_shopping_list": self._execute_create_shopping_list,
            "add_shopping_item": self._execute_add_shopping_item,
            "check_shopping_item": self._execute_check_shopping_item,
            "delete_shopping_item": self._execute_delete_shopping_item,
            "create_chore": self._execute_create_chore,
            "update_chore": self._execute_update_chore,
            "delete_chore": self._execute_delete_chore,
            "complete_chore": self._execute_complete_chore,
            "update_product": self._execute_update_product,
            "delete_product": self._execute_delete_product,
            "use_purchase": self._execute_use_purchase,
            "update_trip": self._execute_update_trip,
            "delete_trip": self._execute_delete_trip,
            "create_trip_expense": self._execute_create_trip_expense,
            "split_trip_expenses": self._execute_split_trip_expenses,
            "generate_family_invite": self._execute_generate_family_invite,
            "join_family": self._execute_join_family,
            "update_profile": self._execute_update_profile,
            "claim_daily_login_reward": self._execute_claim_daily_login_reward,
            "refresh_exchange_rates": self._execute_refresh_exchange_rates,
            "remove_family_member": self._execute_remove_family_member,
            "update_member_role": self._execute_update_member_role,
        }
        handler = action_map.get(action_type)
        if handler:
            return await handler(current_user, payload)

        raise ValueError(f"不支持的 AI 动作:{action_type}")

    async def _execute_multi_action(self, current_user: User, payload: dict) -> tuple[Optional[int], str]:
        steps = payload.get("steps") or []
        if not isinstance(steps, list) or not steps:
            raise ValueError("组合操作不能为空")
        created_trip_id: Optional[int] = None
        messages: list[str] = []
        last_id: Optional[int] = None
        for index, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                raise ValueError(f"第 {index} 步格式无效")
            step_type = step.get("type")
            step_payload = dict(step.get("payload") or {})
            # Common multi-step shorthand: budgets/trip expenses after a newly
            # created trip can omit trip_id/trip_name and bind to the prior step.
            if created_trip_id and step_type in {"create_trip_budget", "create_trip_expense", "split_trip_expenses", "update_trip"}:
                step_payload.setdefault("trip_id", created_trip_id)
            try:
                obj_id, message = await self.execute_agent_action(
                    current_user,
                    AgentActionProposal(type=str(step_type), summary=str(step.get("summary") or step_type), payload=step_payload),
                )
            except Exception as exc:
                raise ValueError(f"组合操作第 {index} 步失败({step.get('summary') or step_type}):{exc}") from exc
            if step_type == "create_trip" and obj_id:
                created_trip_id = int(obj_id)
            last_id = obj_id
            messages.append(f"{index}. {message}")
        return last_id, "组合操作已完成:" + ";".join(messages)

    async def _resolve_family_user_id(self, family_id: int, user_id: Optional[int], fallback: int) -> int:
        if not user_id:
            return fallback
        user = await self._db.scalar(select(User).where(User.id == int(user_id), User.family_id == family_id))
        if not user:
            raise ValueError("指定用户不存在或不在家庭中")
        return int(user.id)

    async def _resolve_currency(self, currency_code: Optional[str]) -> Optional[Currency]:
        if not currency_code:
            return None
        return await self._db.scalar(select(Currency).where(Currency.code == currency_code.upper()))

    async def _resolve_trip(self, family_id: int, trip_id: Optional[int], trip_name: Optional[str]) -> Trip:
        if trip_id:
            trip = await self._db.scalar(select(Trip).where(Trip.id == int(trip_id), Trip.family_id == family_id))
            if trip:
                return trip
            raise ValueError("找不到指定旅行")
        name = (trip_name or "").strip()
        if not name:
            raise ValueError("缺少旅行名称")
        trip = await self._db.scalar(
            select(Trip)
            .where(Trip.family_id == family_id, Trip.name.ilike(f"%{name}%"))
            .order_by(Trip.created_at.desc())
        )
        if not trip:
            raise ValueError(f"找不到旅行:{name}")
        return trip

    async def _execute_create_todo(self, current_user: User, payload: dict) -> Todo:
        family_id = int(current_user.family_id)
        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("待办标题不能为空")
        due_date = None
        if payload.get("due_date"):
            try:
                due_date = date.fromisoformat(str(payload["due_date"]))
            except ValueError:
                raise ValueError("待办截止日期格式应为 YYYY-MM-DD")
        assigned_to = await self._resolve_family_user_id(family_id, payload.get("assigned_to"), current_user.id)
        todo = Todo(
            family_id=family_id,
            title=title,
            description=payload.get("description"),
            assigned_to=assigned_to,
            created_by=current_user.id,
            due_date=due_date,
        )
        self._db.add(todo)
        await self._db.flush()
        return todo

    async def _execute_create_product(self, current_user: User, payload: dict) -> PointProduct:
        family_id = int(current_user.family_id)
        name = str(payload.get("name") or "").strip()
        points_price = int(payload.get("points_price") or 0)
        stock_raw = payload.get("stock")
        stock = int(stock_raw) if stock_raw is not None else None
        if not name:
            raise ValueError("商品名称不能为空")
        if points_price <= 0:
            raise ValueError("商品价格必须大于 0 钻石")
        if stock is not None and stock < 0:
            raise ValueError("商品库存不能小于 0")
        product = PointProduct(
            family_id=family_id,
            name=name,
            description=payload.get("description"),
            points_price=points_price,
            stock=stock,
            image_url=payload.get("image_url"),
            created_by=current_user.id,
        )
        self._db.add(product)
        await self._db.flush()
        return product

    async def _execute_purchase_product(self, current_user: User, payload: dict) -> Purchase:
        family_id = int(current_user.family_id)
        product_id = payload.get("product_id")
        product_name = str(payload.get("product_name") or "").strip()
        query = select(PointProduct).where(PointProduct.family_id == family_id, PointProduct.is_active == True)
        if product_id:
            query = query.where(PointProduct.id == int(product_id))
        elif product_name:
            query = query.where(PointProduct.name.ilike(f"%{product_name}%")).order_by(PointProduct.created_at.desc())
        else:
            raise ValueError("缺少要购买的商品")
        product = await self._db.scalar(query.with_for_update())
        if not product:
            raise ValueError("找不到可购买的商品")
        if current_user.points_balance < product.points_price:
            raise ValueError(f"钻石不足:需要 {product.points_price},当前 {current_user.points_balance}")
        if product.stock is not None and product.stock <= 0:
            raise ValueError("商品库存不足")
        if product.stock is not None:
            result = await self._db.execute(
                update(PointProduct)
                .where(PointProduct.id == product.id, PointProduct.stock > 0)
                .values(stock=PointProduct.stock - 1)
            )
            if result.rowcount == 0:
                raise ValueError("商品库存不足")
        current_user.points_balance -= int(product.points_price)
        purchase = Purchase(product_id=product.id, user_id=current_user.id, points_spent=product.points_price)
        self._db.add(purchase)
        await self._db.flush()
        self._db.add(PointTransaction(
            user_id=current_user.id,
            amount=-int(product.points_price),
            type="purchase",
            reference_id=purchase.id,
            balance_after=current_user.points_balance,
            description=f"AI购买商品: {product.name}",
        ))
        await self._db.flush()
        return purchase

    async def _execute_create_trip(self, current_user: User, payload: dict) -> Trip:
        family_id = int(current_user.family_id)
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("旅行名称不能为空")
        start_date = date.fromisoformat(str(payload["start_date"])) if payload.get("start_date") else None
        end_date = date.fromisoformat(str(payload["end_date"])) if payload.get("end_date") else None
        if start_date and end_date and end_date < start_date:
            raise ValueError("旅行结束日期不能早于开始日期")
        currency = await self._resolve_currency(payload.get("currency_code") or "CNY")
        if payload.get("currency_code") and not currency:
            raise ValueError(f"不支持的货币代码:{payload.get('currency_code')}")
        trip = Trip(
            family_id=family_id,
            name=name,
            destination=payload.get("destination"),
            start_date=start_date,
            end_date=end_date,
            total_budget=float(payload["total_budget"]) if payload.get("total_budget") is not None else None,
            currency_id=currency.id if currency else None,
            status="planned",
            created_by=current_user.id,
        )
        self._db.add(trip)
        await self._db.flush()
        return trip

    async def _execute_create_trip_budget(self, current_user: User, payload: dict) -> TripBudget:
        family_id = int(current_user.family_id)
        trip = await self._resolve_trip(family_id, payload.get("trip_id"), payload.get("trip_name"))
        category = str(payload.get("category") or "").strip()
        amount = float(payload.get("budget_amount") or 0)
        if not category:
            raise ValueError("预算分类不能为空")
        if amount < 0:
            raise ValueError("预算金额不能小于 0")
        budget = TripBudget(trip_id=trip.id, category=category, budget_amount=amount)
        self._db.add(budget)
        await self._db.flush()
        await self._recalculate_trip_total_budget(trip)
        return budget


    # ── Broad AI action helpers ─────────────────────────────────────────────

    def _parse_iso_date(self, value, default: Optional[date] = None) -> Optional[date]:
        if value in (None, ""):
            return default
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value))

    async def _resolve_named_user(self, family_id: int, user_id=None, username: Optional[str] = None, fallback: Optional[int] = None) -> int:
        if user_id:
            return await self._resolve_family_user_id(family_id, int(user_id), fallback or int(user_id))
        name = (username or "").strip()
        if name:
            user = await self._db.scalar(select(User).where(User.family_id == family_id, User.username.ilike(f"%{name}%")))
            if user:
                return int(user.id)
            raise ValueError(f"找不到家庭成员:{name}")
        if fallback is None:
            raise ValueError("缺少用户")
        return int(fallback)

    async def _get_family_obj(self, family_id: int) -> Family:
        family = await self._db.get(Family, family_id)
        if not family:
            raise ValueError("找不到家庭")
        return family

    async def _resolve_shopping_list(self, family_id: int, list_id=None, list_name: Optional[str] = None) -> ShoppingList:
        if list_id:
            item = await self._db.scalar(select(ShoppingList).where(ShoppingList.id == int(list_id), ShoppingList.family_id == family_id))
        else:
            name = (list_name or "").strip()
            q = select(ShoppingList).where(ShoppingList.family_id == family_id, ShoppingList.is_active == True)
            if name:
                q = q.where(ShoppingList.name.ilike(f"%{name}%"))
            q = q.order_by(ShoppingList.created_at.desc())
            item = await self._db.scalar(q)
        if not item:
            raise ValueError("找不到购物清单")
        return item

    async def _resolve_chore(self, family_id: int, chore_id=None, chore_name: Optional[str] = None) -> Chore:
        if chore_id:
            chore = await self._db.scalar(select(Chore).where(Chore.id == int(chore_id), Chore.family_id == family_id))
        else:
            name = (chore_name or "").strip()
            chore = await self._db.scalar(select(Chore).where(Chore.family_id == family_id, Chore.name.ilike(f"%{name}%")).order_by(Chore.created_at.desc())) if name else None
        if not chore:
            raise ValueError("找不到家务")
        return chore

    async def _resolve_product(self, family_id: int, product_id=None, product_name: Optional[str] = None, active_only: bool = False) -> PointProduct:
        q = select(PointProduct).where(PointProduct.family_id == family_id)
        if active_only:
            q = q.where(PointProduct.is_active == True)
        if product_id:
            q = q.where(PointProduct.id == int(product_id))
        else:
            name = (product_name or "").strip()
            if not name:
                raise ValueError("缺少商品")
            q = q.where(PointProduct.name.ilike(f"%{name}%")).order_by(PointProduct.created_at.desc())
        product = await self._db.scalar(q)
        if not product:
            raise ValueError("找不到商品")
        return product

    async def _execute_read_action(self, current_user: User, action: dict) -> Optional[ChatResponse]:
        if not current_user.family_id:
            return ChatResponse(reply="请先加入家庭。")
        family_id = int(current_user.family_id)
        t = action.get("type")
        if t == "query_chore_history":
            rows = (await self._db.execute(select(ChoreCompletion, Chore.name, User.username).join(Chore).join(User, User.id == ChoreCompletion.completed_by).where(Chore.family_id == family_id).order_by(ChoreCompletion.completed_at.desc()).limit(int(action.get("limit") or 10)))).all()
            if not rows:
                return ChatResponse(reply="最近还没有家务完成记录。")
            return ChatResponse(reply="最近家务历史:\n" + "\n".join(f"- {name}:{user} 完成,+{c.points_earned} 钻石,{c.completed_at:%Y-%m-%d %H:%M}" for c, name, user in rows))
        if t == "query_expense_stats":
            start = self._parse_iso_date(action.get("start_date"), None)
            end = self._parse_iso_date(action.get("end_date"), None)
            q = select(ExpenseCategory.name, func.coalesce(func.sum(Expense.amount), 0)).join(ExpenseCategory, ExpenseCategory.id == Expense.category_id).where(Expense.family_id == family_id, Expense.split_only == False)
            if start: q = q.where(Expense.expense_date >= start)
            if end: q = q.where(Expense.expense_date <= end)
            rows = (await self._db.execute(q.group_by(ExpenseCategory.name).order_by(func.sum(Expense.amount).desc()))).all()
            total = sum(float(v or 0) for _, v in rows)
            return ChatResponse(reply=(f"支出合计:{total:.2f}\n" + "\n".join(f"- {name}:{float(v or 0):.2f}" for name, v in rows)) if rows else "没有查到符合条件的支出。")
        if t == "query_income_stats":
            year = int(action.get("year") or date.today().year); month = action.get("month")
            q = select(func.coalesce(func.sum(Income.amount), 0)).where(Income.family_id == family_id, func.extract("year", Income.income_date) == year)
            if month: q = q.where(func.extract("month", Income.income_date) == int(month))
            total = float(await self._db.scalar(q) or 0)
            return ChatResponse(reply=f"收入统计:{year}{f'-{int(month):02d}' if month else ''} 合计 {total:.2f}。")
        if t == "query_trip_budgets":
            trip = await self._resolve_trip(family_id, action.get("trip_id"), action.get("trip_name"))
            budget_rows = (
                await self._db.execute(
                    select(TripBudget)
                    .where(TripBudget.trip_id == trip.id)
                    .order_by(TripBudget.id)
                )
            ).scalars().all()
            if not budget_rows:
                return ChatResponse(reply=f"{trip.name} 还没有设置分类预算。")

            spent_rows = (
                await self._db.execute(
                    select(TripExpense.budget_id, TripExpense.currency_id, TripExpense.expense_date, func.coalesce(func.sum(TripExpense.amount), 0))
                    .where(TripExpense.trip_id == trip.id)
                    .group_by(TripExpense.budget_id, TripExpense.currency_id, TripExpense.expense_date)
                )
            ).all()
            rate_cache: dict[date, dict[int, float]] = {}
            trip_currency_id = int(trip.currency_id) if trip.currency_id else None
            target_rates = await get_usd_rate_map_for_date(self._db, date.today(), currency_ids=[trip_currency_id] if trip_currency_id else None, cache=rate_cache)
            target_rate = float(target_rates.get(trip_currency_id, 1) or 1) if trip_currency_id else 1.0
            spent_by_budget: dict[int, float] = {}
            total_spent = 0.0
            for budget_id, currency_id, expense_date, amount_sum in spent_rows:
                amount = float(amount_sum or 0)
                source_currency_id = int(currency_id or trip_currency_id or 0)
                if source_currency_id and trip_currency_id and source_currency_id != trip_currency_id:
                    usd_amount = await convert_to_usd(self._db, amount, source_currency_id, expense_date or date.today(), rate_cache)
                    amount = usd_amount * target_rate
                total_spent += amount
                if budget_id is not None:
                    spent_by_budget[int(budget_id)] = spent_by_budget.get(int(budget_id), 0.0) + amount

            total_budget = sum(float(b.budget_amount or 0) for b in budget_rows)
            lines = []
            for budget in budget_rows:
                budget_amount = float(budget.budget_amount or 0)
                spent = float(spent_by_budget.get(int(budget.id), 0.0))
                remaining = budget_amount - spent
                lines.append(f"- {budget.category}：预算 {budget_amount:.2f}，已花 {spent:.2f}，剩余 {remaining:.2f}")
            return ChatResponse(reply=f"{trip.name} 旅行预算合计 {total_budget:.2f}，支出合计 {total_spent:.2f}。\n" + "\n".join(lines))
        if t == "query_trip_stats":
            trip = await self._resolve_trip(family_id, action.get("trip_id"), action.get("trip_name"))
            rows = (await self._db.execute(select(func.coalesce(func.sum(TripExpense.amount), 0), func.count(TripExpense.id)).where(TripExpense.trip_id == trip.id))).one()
            return ChatResponse(reply=f"{trip.name} 旅行统计:支出合计 {float(rows[0] or 0):.2f},共 {rows[1]} 笔;预算 {float(trip.total_budget or 0):.2f}。")
        if t == "query_family_members":
            rows = (await self._db.execute(select(User).where(User.family_id == family_id).order_by(User.role.desc(), User.username))).scalars().all()
            return ChatResponse(reply="家庭成员:\n" + "\n".join(f"- {u.username}(ID {u.id},{u.role},钻石 {u.points_balance})" for u in rows))
        if t == "query_user_points":
            return ChatResponse(reply=f"你当前有 {current_user.points_balance} 钻石。")
        if t == "query_point_transactions":
            rows = (await self._db.execute(select(PointTransaction).where(PointTransaction.user_id == current_user.id).order_by(PointTransaction.created_at.desc()).limit(int(action.get("limit") or 10)))).scalars().all()
            return ChatResponse(reply="最近钻石交易:\n" + "\n".join(f"- {tx.created_at:%Y-%m-%d} {tx.amount:+d}:{tx.description or tx.type},余额 {tx.balance_after}" for tx in rows) if rows else "暂无钻石交易记录。")
        if t == "query_export_link":
            kind = action.get("kind") or "monthly-report"
            year = int(action.get("year") or date.today().year); month = int(action.get("month") or date.today().month)
            if kind == "expenses": url = "/api/v1/export/expenses"
            elif kind == "incomes": url = "/api/v1/export/incomes"
            else: url = f"/api/v1/export/monthly-report?year={year}&month={month}"
            return ChatResponse(reply=f"可以从这个导出接口下载:{url}")
        return None

    async def _execute_create_shopping_list(self, current_user: User, payload: dict):
        name = str(payload.get("name") or "").strip()
        if not name: raise ValueError("清单名称不能为空")
        obj = ShoppingList(family_id=current_user.family_id, name=name, created_by=current_user.id)
        self._db.add(obj); await self._db.flush(); return int(obj.id), "购物清单已创建"

    async def _execute_add_shopping_item(self, current_user: User, payload: dict):
        family_id = int(current_user.family_id)
        lst = await self._resolve_shopping_list(family_id, payload.get("list_id"), payload.get("list_name"))
        store = None
        if payload.get("store_id") or payload.get("store_name"):
            q = select(Store).where(Store.family_id == family_id)
            q = q.where(Store.id == int(payload["store_id"])) if payload.get("store_id") else q.where(Store.name.ilike(f"%{payload.get('store_name')}%"))
            store = await self._db.scalar(q)
        name = str(payload.get("name") or "").strip()
        if not name: raise ValueError("购物项名称不能为空")
        obj = ShoppingItem(list_id=lst.id, store_id=store.id if store else None, name=name, quantity=int(payload.get("quantity") or 1), unit=payload.get("unit"), note=payload.get("note"), added_by=current_user.id)
        self._db.add(obj); await self._db.flush(); return int(obj.id), "购物项已添加"

    async def _execute_check_shopping_item(self, current_user: User, payload: dict):
        item = await self._db.scalar(select(ShoppingItem).join(ShoppingList).where(ShoppingItem.id == int(payload.get("item_id")), ShoppingList.family_id == current_user.family_id))
        if not item: raise ValueError("找不到购物项")
        checked = bool(payload.get("is_checked", True)); item.is_checked = checked; item.checked_by = current_user.id if checked else None; item.checked_at = datetime.utcnow() if checked else None; item.version += 1
        await self._db.flush(); return int(item.id), "购物项已更新"

    async def _execute_delete_shopping_item(self, current_user: User, payload: dict):
        item = await self._db.scalar(select(ShoppingItem).join(ShoppingList).where(ShoppingItem.id == int(payload.get("item_id")), ShoppingList.family_id == current_user.family_id))
        if not item: raise ValueError("找不到购物项")
        await self._db.delete(item); await self._db.flush(); return None, "购物项已删除"

    async def _execute_update_todo(self, current_user: User, payload: dict):
        todo = await self._db.scalar(select(Todo).where(Todo.id == int(payload.get("todo_id")), Todo.family_id == current_user.family_id))
        if not todo: raise ValueError("找不到待办")
        for f in ("title", "description"):
            if f in payload and payload[f] is not None: setattr(todo, f, payload[f])
        if "assigned_to" in payload: todo.assigned_to = await self._resolve_family_user_id(int(current_user.family_id), payload.get("assigned_to"), current_user.id)
        if "due_date" in payload: todo.due_date = self._parse_iso_date(payload.get("due_date"), None)
        await self._db.flush(); return int(todo.id), "待办已更新"

    async def _execute_delete_todo(self, current_user: User, payload: dict):
        todo = await self._db.scalar(select(Todo).where(Todo.id == int(payload.get("todo_id")), Todo.family_id == current_user.family_id))
        if not todo: raise ValueError("找不到待办")
        await self._db.delete(todo); await self._db.flush(); return None, "待办已删除"

    async def _execute_complete_todo(self, current_user: User, payload: dict):
        todo = await self._db.scalar(select(Todo).where(Todo.id == int(payload.get("todo_id")), Todo.family_id == current_user.family_id))
        if not todo: raise ValueError("找不到待办")
        todo.is_completed = bool(payload.get("is_completed", True)); todo.completed_by = current_user.id if todo.is_completed else None; todo.completed_at = datetime.utcnow() if todo.is_completed else None
        await self._db.flush(); return int(todo.id), "待办已完成" if todo.is_completed else "待办已取消完成"

    async def _execute_create_chore(self, current_user: User, payload: dict):
        name = str(payload.get("name") or "").strip(); points = int(payload.get("points_reward") or 0)
        if not name or points <= 0: raise ValueError("家务名称和奖励钻石必填")
        assigned = await self._resolve_family_user_id(int(current_user.family_id), payload.get("assigned_to"), current_user.id) if payload.get("assigned_to") else None
        chore = Chore(family_id=current_user.family_id, name=name, description=payload.get("description"), points_reward=points, assigned_to=assigned, created_by=current_user.id, recurrence=payload.get("recurrence") or "once", repeat_days=payload.get("repeat_days"), due_date=self._parse_iso_date(payload.get("due_date"), None), is_active=True)
        self._db.add(chore); await self._db.flush(); return int(chore.id), "家务已创建"

    async def _execute_update_chore(self, current_user: User, payload: dict):
        chore = await self._resolve_chore(int(current_user.family_id), payload.get("chore_id"), payload.get("chore_name"))
        for f in ("name", "description", "recurrence", "repeat_days", "is_active"):
            if f in payload and payload[f] is not None: setattr(chore, f, payload[f])
        if "points_reward" in payload: chore.points_reward = int(payload["points_reward"])
        if "assigned_to" in payload: chore.assigned_to = await self._resolve_family_user_id(int(current_user.family_id), payload.get("assigned_to"), current_user.id) if payload.get("assigned_to") else None
        if "due_date" in payload: chore.due_date = self._parse_iso_date(payload.get("due_date"), None)
        await self._db.flush(); return int(chore.id), "家务已更新"

    async def _execute_delete_chore(self, current_user: User, payload: dict):
        chore = await self._resolve_chore(int(current_user.family_id), payload.get("chore_id"), payload.get("chore_name")); chore.is_active = False; await self._db.flush(); return int(chore.id), "家务已停用"

    async def _execute_complete_chore(self, current_user: User, payload: dict):
        chore = await self._resolve_chore(int(current_user.family_id), payload.get("chore_id"), payload.get("chore_name"))
        if not chore.is_active: raise ValueError("家务已停用")
        completion = ChoreCompletion(chore_id=chore.id, completed_by=current_user.id, points_earned=chore.points_reward)
        self._db.add(completion); await self._db.flush(); current_user.points_balance += chore.points_reward
        self._db.add(PointTransaction(user_id=current_user.id, amount=chore.points_reward, type="chore", reference_id=completion.id, balance_after=current_user.points_balance, description=f"AI完成家务: {chore.name}"))
        if chore.recurrence == "once": chore.is_active = False
        await self._db.flush(); return int(completion.id), "家务已完成,钻石已发放"

    async def _execute_create_income(self, current_user: User, payload: dict):
        currency = await self._resolve_currency(payload.get("currency_code") or "CNY")
        if not currency: raise ValueError("不支持的货币")
        income = Income(family_id=current_user.family_id, user_id=await self._resolve_family_user_id(int(current_user.family_id), payload.get("user_id"), current_user.id), amount=float(payload.get("amount") or 0), currency_id=currency.id, source=payload.get("source"), income_date=self._parse_iso_date(payload.get("income_date"), date.today()), description=payload.get("description"), reserve_mode=payload.get("reserve_mode"), reserve_value=payload.get("reserve_value"), big_expense_reserved=float(payload.get("big_expense_reserved") or 0))
        self._db.add(income); await self._db.flush(); return int(income.id), "收入已记录"

    async def _execute_update_income(self, current_user: User, payload: dict):
        income = await self._db.scalar(select(Income).where(Income.id == int(payload.get("income_id")), Income.family_id == current_user.family_id))
        if not income: raise ValueError("找不到收入")
        for f in ("amount", "source", "description", "reserve_mode", "reserve_value", "big_expense_reserved"):
            if f in payload and payload[f] is not None: setattr(income, f, payload[f])
        if "income_date" in payload: income.income_date = self._parse_iso_date(payload.get("income_date"), income.income_date)
        if "currency_code" in payload:
            c = await self._resolve_currency(payload.get("currency_code"));
            if not c: raise ValueError("不支持的货币"); income.currency_id = c.id
        await self._db.flush(); return int(income.id), "收入已更新"

    async def _execute_delete_income(self, current_user: User, payload: dict):
        income = await self._db.scalar(select(Income).where(Income.id == int(payload.get("income_id")), Income.family_id == current_user.family_id))
        if not income: raise ValueError("找不到收入")
        await self._db.delete(income); await self._db.flush(); return None, "收入已删除"

    async def _execute_update_expense(self, current_user: User, payload: dict):
        expense = await self._db.scalar(select(Expense).where(Expense.id == int(payload.get("expense_id")), Expense.family_id == current_user.family_id))
        if not expense: raise ValueError("找不到支出")
        if "amount" in payload: expense.amount = float(payload["amount"])
        if "description" in payload: expense.description = payload.get("description")
        if "expense_date" in payload: expense.expense_date = self._parse_iso_date(payload.get("expense_date"), expense.expense_date)
        if "category_name" in payload:
            cat = await self._db.scalar(select(ExpenseCategory).where(ExpenseCategory.family_id == current_user.family_id, ExpenseCategory.name == payload.get("category_name")))
            if not cat: raise ValueError("找不到支出分类")
            expense.category_id = cat.id; expense.is_big_expense = bool(cat.is_big_expense)
        if "currency_code" in payload:
            c = await self._resolve_currency(payload.get("currency_code"));
            if not c: raise ValueError("不支持的货币"); expense.currency_id = c.id
        expense.version += 1; await self._db.flush(); await invalidate_family_expense_cache(int(current_user.family_id)); return int(expense.id), "支出已更新"

    async def _execute_delete_expense(self, current_user: User, payload: dict):
        expense = await self._db.scalar(select(Expense).where(Expense.id == int(payload.get("expense_id")), Expense.family_id == current_user.family_id))
        if not expense: raise ValueError("找不到支出")
        await self._db.delete(expense); await self._db.flush(); await invalidate_family_expense_cache(int(current_user.family_id)); return None, "支出已删除"

    async def _execute_settle_all_splits(self, current_user: User, payload: dict):
        now = datetime.utcnow(); result = await self._db.execute(update(ExpenseSplit).where(ExpenseSplit.user_id == current_user.id, ExpenseSplit.is_paid == False).values(is_paid=True, paid_at=now))
        await self._db.flush(); return None, f"已结算 {result.rowcount or 0} 条分摊"

    async def _execute_mark_split_paid(self, current_user: User, payload: dict):
        split = await self._db.scalar(select(ExpenseSplit).join(Expense).where(ExpenseSplit.id == int(payload.get("split_id")), Expense.family_id == current_user.family_id))
        if not split: raise ValueError("找不到分摊记录")
        split.is_paid = bool(payload.get("is_paid", True)); split.paid_at = datetime.utcnow() if split.is_paid else None; await self._db.flush(); return int(split.id), "分摊状态已更新"

    async def _execute_update_product(self, current_user: User, payload: dict):
        product = await self._resolve_product(int(current_user.family_id), payload.get("product_id"), payload.get("product_name"))
        for f in ("name", "description", "image_url", "is_active"):
            if f in payload and payload[f] is not None: setattr(product, f, payload[f])
        if "points_price" in payload: product.points_price = int(payload["points_price"])
        if "stock" in payload: product.stock = int(payload["stock"]) if payload.get("stock") is not None else None
        await self._db.flush(); return int(product.id), "商品已更新"

    async def _execute_delete_product(self, current_user: User, payload: dict):
        product = await self._resolve_product(int(current_user.family_id), payload.get("product_id"), payload.get("product_name")); product.is_active = False; await self._db.flush(); return int(product.id), "商品已下架"

    async def _execute_use_purchase(self, current_user: User, payload: dict):
        purchase = await self._db.scalar(select(Purchase).join(PointProduct).where(Purchase.id == int(payload.get("purchase_id")), Purchase.user_id == current_user.id, PointProduct.family_id == current_user.family_id))
        if not purchase: raise ValueError("找不到已购买商品")
        purchase.status = "used"; purchase.use_count += 1; purchase.used_at = datetime.utcnow(); await self._db.flush(); return int(purchase.id), "已使用购买商品"

    async def _execute_update_trip(self, current_user: User, payload: dict):
        trip = await self._resolve_trip(int(current_user.family_id), payload.get("trip_id"), payload.get("trip_name"))
        for f in ("name", "destination", "status"):
            if f in payload and payload[f] is not None: setattr(trip, f, payload[f])
        if "start_date" in payload: trip.start_date = self._parse_iso_date(payload.get("start_date"), None)
        if "end_date" in payload: trip.end_date = self._parse_iso_date(payload.get("end_date"), None)
        if "total_budget" in payload: trip.total_budget = float(payload["total_budget"]) if payload.get("total_budget") is not None else None
        await self._db.flush(); return int(trip.id), "旅行已更新"

    async def _execute_delete_trip(self, current_user: User, payload: dict):
        trip = await self._resolve_trip(int(current_user.family_id), payload.get("trip_id"), payload.get("trip_name")); await self._db.delete(trip); await self._db.flush(); return None, "旅行已删除"

    async def _execute_create_trip_expense(self, current_user: User, payload: dict):
        trip = await self._resolve_trip(int(current_user.family_id), payload.get("trip_id"), payload.get("trip_name"))
        if payload.get("currency_code"):
            currency = await self._resolve_currency(payload.get("currency_code"))
        elif trip.currency_id:
            currency = await self._db.get(Currency, int(trip.currency_id))
        else:
            currency = None
        exp = TripExpense(trip_id=trip.id, budget_id=payload.get("budget_id"), user_id=await self._resolve_family_user_id(int(current_user.family_id), payload.get("user_id"), current_user.id), amount=float(payload.get("amount") or 0), currency_id=currency.id if currency else None, description=payload.get("description"), expense_date=self._parse_iso_date(payload.get("expense_date"), date.today()))
        self._db.add(exp); await self._db.flush(); return int(exp.id), "旅行支出已添加"

    async def _execute_split_trip_expenses(self, current_user: User, payload: dict):
        trip = await self._resolve_trip(int(current_user.family_id), payload.get("trip_id"), payload.get("trip_name")); ids = payload.get("expense_ids") or []
        participants = payload.get("participant_user_ids") or [u.id for u in (await self._db.execute(select(User).where(User.family_id == current_user.family_id))).scalars().all()]
        count = 0
        for exp in (await self._db.execute(select(TripExpense).where(TripExpense.trip_id == trip.id, TripExpense.id.in_([int(x) for x in ids])))).scalars().all() if ids else []:
            share = float(exp.amount) / max(len(participants), 1)
            currency = await self._db.get(Currency, int(exp.currency_id)) if exp.currency_id else None
            source = ExpenseProposal(amount=float(exp.amount), currency_code=currency.code if currency else "CNY", category_name=str(payload.get("category_name") or "旅行"), description=exp.description or f"{trip.name}旅行分摊", expense_date=(exp.expense_date or date.today()).isoformat(), split_only=True, splits=[{"user_id": int(uid), "share_amount": share} for uid in participants], payer_user_id=exp.user_id)
            created = await self.execute_expense(current_user, source); exp.split_source_expense_id = created.id; count += 1
        await self._db.flush(); return None, f"已为 {count} 笔旅行支出创建分摊"

    async def _execute_generate_family_invite(self, current_user: User, payload: dict):
        import secrets, string
        family = await self._get_family_obj(int(current_user.family_id)); family.invite_code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8)); await self._db.flush(); return None, f"新的家庭邀请码:{family.invite_code}"

    async def _execute_join_family(self, current_user: User, payload: dict):
        code = str(payload.get("invite_code") or "").strip().upper(); family = await self._db.scalar(select(Family).where(Family.invite_code == code))
        if not family: raise ValueError("邀请码无效")
        current_user.family_id = family.id; await self._db.flush(); return int(family.id), "已加入家庭"

    async def _execute_update_profile(self, current_user: User, payload: dict):
        for f in ("username", "email", "avatar_url"):
            if f in payload and payload[f]: setattr(current_user, f, payload[f])
        await self._db.flush(); return int(current_user.id), "个人资料已更新"

    async def _execute_claim_daily_login_reward(self, current_user: User, payload: dict):
        today = date.today()
        today_str = today.isoformat()
        last_reward = current_user.last_daily_login_reward_date
        if str(last_reward or "") == today_str: return int(current_user.id), "今天已经签到过了"
        amount = int(payload.get("amount") or 10); current_user.points_balance += amount; current_user.last_daily_login_reward_date = today_str
        self._db.add(PointTransaction(user_id=current_user.id, amount=amount, type="bonus", balance_after=current_user.points_balance, description="AI每日签到")); await self._db.flush(); return int(current_user.id), f"签到成功,获得 {amount} 钻石"

    async def _execute_refresh_exchange_rates(self, current_user: User, payload: dict):
        from app.models.currency import ExchangeRate
        from app.utils.currency import fetch_exchange_rates, get_default_rates
        rates = await fetch_exchange_rates("USD") or get_default_rates()
        currencies = {c.code: c.id for c in (await self._db.execute(select(Currency))).scalars().all()}
        usd_id = currencies.get("USD")
        if not usd_id:
            raise ValueError("数据库中缺少 USD 货币")
        updated = 0
        for code, rate in rates.items():
            if code not in currencies or code == "USD":
                continue
            existing = await self._db.scalar(select(ExchangeRate).where(ExchangeRate.from_currency_id == usd_id, ExchangeRate.to_currency_id == currencies[code]))
            if existing:
                existing.rate = float(rate)
            else:
                self._db.add(ExchangeRate(from_currency_id=usd_id, to_currency_id=currencies[code], rate=float(rate)))
            updated += 1
        await self._db.flush(); return None, f"已刷新 {updated} 个汇率"

    async def _execute_remove_family_member(self, current_user: User, payload: dict):
        if current_user.role not in ("admin", "super_admin"):
            raise ValueError("权限不足:只有管理员才能移除家庭成员")
        family_id = int(current_user.family_id)
        user_id = payload.get("user_id")
        username = str(payload.get("username") or "").strip() or None
        if user_id:
            target = await self._db.scalar(select(User).where(User.id == int(user_id), User.family_id == family_id))
        elif username:
            target = await self._db.scalar(select(User).where(User.username == username, User.family_id == family_id))
        else:
            raise ValueError("缺少 user_id 或 username")
        if not target:
            raise ValueError("找不到该家庭成员")
        if target.id == current_user.id:
            raise ValueError("不能移除自己")
        if target.role == "super_admin":
            raise ValueError("超级管理员不能被移除")
        if target.role == "admin" and current_user.role != "super_admin":
            raise ValueError("仅超级管理员可以移除管理员")
        target.family_id = None
        target.role = "member"
        await self._db.flush()
        return int(target.id), f"已将 {target.username} 移出家庭"

    async def _execute_update_member_role(self, current_user: User, payload: dict):
        if current_user.role != "super_admin":
            raise ValueError("权限不足:只有超级管理员才能修改成员角色")
        family_id = int(current_user.family_id)
        user_id = payload.get("user_id")
        username = str(payload.get("username") or "").strip() or None
        new_role = str(payload.get("new_role") or "").strip()
        if new_role not in ("admin", "member"):
            raise ValueError("角色只能是 admin 或 member")
        if user_id:
            target = await self._db.scalar(select(User).where(User.id == int(user_id), User.family_id == family_id))
        elif username:
            target = await self._db.scalar(select(User).where(User.username == username, User.family_id == family_id))
        else:
            raise ValueError("缺少 user_id 或 username")
        if not target:
            raise ValueError("找不到该家庭成员")
        if target.id == current_user.id:
            raise ValueError("不能修改自己的角色")
        if target.role == "super_admin":
            raise ValueError("超级管理员角色不可更改")
        target.role = new_role
        await self._db.flush()
        role_label = "管理员" if new_role == "admin" else "普通成员"
        return int(target.id), f"已将 {target.username} 设为{role_label}"

    async def _recalculate_trip_total_budget(self, trip: Trip) -> None:
        total = await self._db.scalar(
            select(func.coalesce(func.sum(TripBudget.budget_amount), 0)).where(TripBudget.trip_id == trip.id)
        )
        trip.total_budget = float(total or 0)
        await self._db.flush()
