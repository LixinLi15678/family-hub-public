"""
AI agent business logic.

Responsibilities:
- Build system prompt from current DB context (categories, members, memories).
- Call OpenRouter via openrouter_client.
- Parse <action>…</action> blocks from LLM responses.
- Persist memories immediately when the LLM requests it.
- Return structured expense proposals for confirmation-first writes.
"""
import json
import logging
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_memory import AiMemory
from app.models.expense import Expense, ExpenseCategory, ExpenseSplit
from app.models.user import User
from app.models.currency import Currency
from app.schemas.ai import ChatMessage, ChatResponse, ExpenseProposal, MemoryResponse
from app.services import openrouter_client
from app.services.exchange_rate_service import convert_to_usd, get_usd_rate_map_for_date
from app.utils.cache import invalidate_family_expense_cache

logger = logging.getLogger(__name__)

_ACTION_RE = re.compile(r"<action>\s*(.*?)\s*</action>", re.DOTALL)

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "family_hub_agent.md"


@lru_cache(maxsize=1)
def _load_agent_instructions() -> str:
    """Load the maintainable markdown instruction document sent to the model."""
    try:
        return _PROMPT_PATH.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Could not load AI agent instructions from %s", _PROMPT_PATH)
        return "你是糯米团子饲养员，Family Hub 的家庭操作代理。写操作必须先确认。"


_CONTEXT_PROMPT_TEMPLATE = """\
今天的日期：{today}

## 当前家庭成员
{members}

## 可用支出分类（请严格使用这些名称）
{categories}

## 重要记忆与规则（必须遵守）
{memories}

请结合上面的家庭上下文和系统说明决定是否输出动作块。
"""


def _build_system_prompt(
    today: str,
    members: list[dict],
    categories: list[str],
    memories: list[str],
) -> str:
    members_text = "\n".join(
        f"- {m['username']}（ID: {m['id']}）" for m in members
    ) or "（暂无家庭成员）"

    categories_text = "\n".join(f"- {c}" for c in categories) or "（暂无分类）"

    memories_text = "\n".join(f"- {m}" for m in memories) or "（暂无记忆）"

    context_prompt = _CONTEXT_PROMPT_TEMPLATE.format(
        today=today,
        members=members_text,
        categories=categories_text,
        memories=memories_text,
    )
    return f"{_load_agent_instructions()}\n\n---\n\n# 当前 Family Hub 上下文\n\n{context_prompt}"


def _parse_action(content: str) -> tuple[str, Optional[dict]]:
    """
    Extract the <action>…</action> block from the LLM response.
    Returns (clean_reply, action_dict).  clean_reply has the block stripped.
    """
    match = _ACTION_RE.search(content)
    if not match:
        return content.strip(), None

    clean_reply = (content[: match.start()] + content[match.end() :]).strip()
    raw = match.group(1)
    try:
        action = json.loads(raw)
        return clean_reply, action
    except json.JSONDecodeError:
        logger.warning("AI returned malformed action JSON: %s", raw)
        return content.strip(), None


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
            select(User.id, User.username)
            .where(User.family_id == family_id)
        )
        return [{"id": row[0], "username": row[1]} for row in result.all()]

    async def _load_memory_texts(self, family_id: int) -> list[str]:
        result = await self._db.execute(
            select(AiMemory.content)
            .where(AiMemory.family_id == family_id)
            .order_by(AiMemory.created_at.desc())
            .limit(20)
        )
        return [row[0] for row in result.all()]

    # ── Deterministic finance queries ───────────────────────────────────────

    def _extract_total_query_keyword(self, text: str) -> Optional[str]:
        """Detect simple natural-language total-spend queries, e.g. 狼人杀一共花了多少钱."""
        normalized = text.strip()
        if not normalized:
            return None
        if not any(token in normalized for token in ("多少钱", "花了多少", "花了多少钱", "总共", "一共", "合计")):
            return None
        cleaned = re.sub(r"^(帮我|麻烦|请|查一下|查查|看看|统计一下|算一下|我想知道)", "", normalized)
        cleaned = re.sub(r"(一共|总共|总计|合计)?(花了)?多少钱[？?]?$", "", cleaned)
        cleaned = re.sub(r"^(查一下|查查|看看|统计一下|算一下)", "", cleaned).strip(" ，,。？?")
        return cleaned or None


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
        text: str,
        *,
        keyword: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Optional[ChatResponse]:
        keyword = (keyword or self._extract_total_query_keyword(text) or "").strip()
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
        if not current_user.family_id:
            return ChatResponse(reply="请先加入或创建一个家庭，才能使用糯米团子饲养员哦～")

        family_id = current_user.family_id
        today = date.today().isoformat()

        categories, members, memory_texts = (
            await self._load_categories(family_id),
            await self._load_members(family_id),
            await self._load_memory_texts(family_id),
        )

        latest_user_text = next((m.content for m in reversed(messages) if m.role == "user"), "")

        system_prompt = _build_system_prompt(today, members, categories, memory_texts)

        llm_messages: list[dict] = [{"role": "system", "content": system_prompt}]
        llm_messages += [{"role": m.role, "content": m.content} for m in messages]

        try:
            raw_reply = await openrouter_client.chat_completion(llm_messages)
        except ValueError as exc:
            # API key not configured
            logger.error("OpenRouter key missing: %s", exc)
            return ChatResponse(reply="AI 服务尚未配置，请联系管理员设置 OPENROUTER_API_KEY。")
        except Exception as exc:
            logger.error("OpenRouter call failed: %s", exc)
            return ChatResponse(reply="AI 服务暂时不可用，请稍后再试～")

        clean_reply, action = _parse_action(raw_reply)

        if action is None:
            return ChatResponse(reply=clean_reply)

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
                return ChatResponse(reply=clean_reply or "你想查哪一项支出的总额？比如可以说：查一下狼人杀一共花了多少钱。")
            query_reply = await self._answer_expense_total_query(
                family_id,
                latest_user_text,
                keyword=keyword,
                start_date=action.get("start_date"),
                end_date=action.get("end_date"),
            )
            return query_reply or ChatResponse(reply=clean_reply or f"我没能解析出“{keyword}”相关的支出查询。")

        if action_type == "create_expense":
            try:
                proposal = ExpenseProposal(
                    amount=float(action["amount"]),
                    currency_code=str(action.get("currency_code") or "CNY"),
                    category_name=str(action.get("category_name") or ""),
                    description=action.get("description"),
                    expense_date=str(action.get("expense_date") or today),
                    is_big_expense=bool(action.get("is_big_expense", False)),
                    split_only=bool(action.get("split_only", False)),
                    splits=action.get("splits"),
                    payer_user_id=action.get("payer_user_id"),
                )
                return ChatResponse(reply=clean_reply, pending_action=proposal)
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("Could not parse expense proposal from action: %s — %s", action, exc)
                return ChatResponse(reply=clean_reply)

        return ChatResponse(reply=clean_reply)

    # ── Expense execution ────────────────────────────────────────────────────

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
        cat_result = await self._db.execute(
            select(ExpenseCategory).where(
                ExpenseCategory.family_id == family_id,
                ExpenseCategory.name == proposal.category_name,
            )
        )
        category = cat_result.scalar_one_or_none()
        if not category:
            # Fallback: pick any category to avoid blocking, but log the gap
            logger.warning(
                "Category '%s' not found for family %s; attempting partial match",
                proposal.category_name,
                family_id,
            )
            cat_result2 = await self._db.execute(
                select(ExpenseCategory).where(
                    ExpenseCategory.family_id == family_id,
                    ExpenseCategory.name.ilike(f"%{proposal.category_name}%"),
                )
            )
            category = cat_result2.scalar_one_or_none()
            if not category:
                raise ValueError(f"找不到支出分类：{proposal.category_name}")

        # Resolve currency by code
        cur_result = await self._db.execute(
            select(Currency).where(Currency.code == proposal.currency_code.upper())
        )
        currency = cur_result.scalar_one_or_none()
        if not currency:
            raise ValueError(f"不支持的货币代码：{proposal.currency_code}")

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
        if proposal.splits:
            for split_entry in proposal.splits:
                split = ExpenseSplit(
                    expense_id=expense.id,
                    user_id=int(split_entry["user_id"]),
                    share_amount=float(split_entry["share_amount"]),
                    share_percentage=split_entry.get("share_percentage"),
                )
                self._db.add(split)

        await self._db.flush()

        # Diamond spend rebuild (same as expense router)
        if not expense.split_only:
            await rebuild_expense_diamond_spends(self._db, expense)

        # Sync split-only allocations if applicable
        if expense.split_only and proposal.splits:
            await sync_split_only_allocations(self._db, expense)

        await invalidate_family_expense_cache(family_id)

        return expense
