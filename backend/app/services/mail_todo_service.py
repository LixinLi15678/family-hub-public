"""Email-to-todo sync service.

Fetches mailbox messages over IMAP, asks the configured LLM whether a message
should become a todo, then creates a reviewable Family Hub todo. Messages are
never marked read or deleted.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import imaplib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from email import message_from_bytes
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import Optional

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models.mail_todo import MailTodoAccount, MailTodoMessage
from app.models.todo import Todo
from app.models.user import User

PROVIDER_CONFIG = {
    "gmail": {
        "label": "Gmail",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "credential_hint": "使用 Google App Password / 应用专用密码",
    },
    "qq": {
        "label": "QQ 邮箱",
        "imap_host": "imap.qq.com",
        "imap_port": 993,
        "credential_hint": "使用 QQ 邮箱 IMAP/SMTP 授权码",
    },
    "163": {
        "label": "163 邮箱",
        "imap_host": "imap.163.com",
        "imap_port": 993,
        "credential_hint": "使用 163 邮箱客户端授权码",
    },
}


@dataclass
class MailCandidate:
    message_key: str
    subject: str
    sender: str
    received_at: Optional[datetime]
    body_preview: str


@dataclass
class MailTodoDecision:
    should_create: bool
    title: str
    reason: str
    description: str = ""


@dataclass
class MailTodoSyncResult:
    account_id: int
    checked_count: int = 0
    created_count: int = 0
    skipped_count: int = 0
    error_count: int = 0
    message: str = "同步完成"


def _secret_value(value: object) -> str:
    if hasattr(value, "get_secret_value"):
        return str(value.get_secret_value())
    return str(value or "")


def _fernet() -> Fernet:
    secret = _secret_value(settings.JWT_SECRET_KEY)
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_mail_secret(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_mail_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("邮箱凭证无法解密，请重新保存授权码") from exc


def provider_config(provider: str) -> dict:
    key = provider.lower()
    if key not in PROVIDER_CONFIG:
        raise ValueError("Unsupported mail provider")
    return PROVIDER_CONFIG[key]


def _decode_mime(value: Optional[str]) -> str:
    if not value:
        return ""
    parts: list[str] = []
    for chunk, encoding in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(encoding or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def _message_body(msg: Message) -> str:
    parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            if content_type not in {"text/plain", "text/html"}:
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            parts.append(text)
            if len("\n".join(parts)) > 2500:
                break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            parts.append(payload.decode(charset, errors="replace"))
    text = "\n".join(parts)
    return " ".join(text.replace("\r", "\n").split())[:2000]


def _mail_search_criteria(account: MailTodoAccount) -> str:
    since = (datetime.utcnow() - timedelta(days=7)).strftime("%d-%b-%Y")
    if account.unread_only:
        return f'(UNSEEN SINCE "{since}")'
    return f'(SINCE "{since}")'


def _send_imap_client_id(mail: imaplib.IMAP4_SSL) -> None:
    """Send IMAP ID metadata for providers that reject anonymous clients.

    NetEase mailboxes (163/188) may reject EXAMINE/SELECT after login with
    "Unsafe Login" unless the client identifies itself first. Unsupported ID
    commands are non-fatal for other providers.
    """
    previous = imaplib.Commands.get("ID")
    imaplib.Commands["ID"] = ("AUTH", "SELECTED")
    try:
        mail._simple_command(
            "ID",
            '("name" "Family Hub" "version" "2.11.1" "vendor" "Family Hub" "support-email" "kefu@188.com")',
        )
    except Exception:
        # Servers that do not support RFC 2971 ID can continue normally.
        pass
    finally:
        if previous is None:
            imaplib.Commands.pop("ID", None)
        else:
            imaplib.Commands["ID"] = previous


def _select_inbox_readonly(mail: imaplib.IMAP4_SSL) -> None:
    """Enter SELECTED state before issuing SEARCH commands.

    IMAP SEARCH is only legal after a mailbox has been selected. Some servers
    return a non-OK response from EXAMINE/SELECT without raising, so checking
    the command response and imaplib state keeps the later SEARCH from failing
    with the less helpful "illegal in state AUTH" error.
    """
    status, data = mail.select("INBOX", readonly=True)
    if status != "OK":
        detail = " ".join(
            item.decode("utf-8", errors="replace") if isinstance(item, bytes) else str(item)
            for item in (data or [])
        ).strip()
        raise RuntimeError(f"IMAP 选择收件箱失败：{detail or status}")
    if getattr(mail, "state", None) != "SELECTED":
        raise RuntimeError("IMAP 未进入已选中邮箱状态，无法搜索邮件")


def _fetch_candidates_sync(account: MailTodoAccount, password: str, limit: int, scan_limit: int | None = None) -> list[MailCandidate]:
    candidates: list[MailCandidate] = []
    with imaplib.IMAP4_SSL(account.imap_host, account.imap_port, timeout=25) as mail:
        mail.login(account.email, password)
        _send_imap_client_id(mail)
        _select_inbox_readonly(mail)
        status, data = mail.uid("search", None, _mail_search_criteria(account))
        if status != "OK":
            raise RuntimeError("IMAP 搜索失败")
        effective_scan_limit = scan_limit if scan_limit is not None else limit
        uids = (data[0] or b"").split()[-effective_scan_limit:]
        for uid in reversed(uids):
            status, items = mail.uid("fetch", uid, "(RFC822)")
            if status != "OK" or not items:
                continue
            raw = next((item[1] for item in items if isinstance(item, tuple)), None)
            if not raw:
                continue
            msg = message_from_bytes(raw)
            message_id = (msg.get("Message-ID") or "").strip()
            message_key = message_id or f"uid:{uid.decode()}"
            received_at = None
            try:
                if msg.get("Date"):
                    received_at = parsedate_to_datetime(msg.get("Date")).replace(tzinfo=None)
            except Exception:
                received_at = None
            candidates.append(MailCandidate(
                message_key=message_key[:255],
                subject=_decode_mime(msg.get("Subject"))[:255],
                sender=_decode_mime(msg.get("From"))[:255],
                received_at=received_at,
                body_preview=_message_body(msg),
            ))
        try:
            mail.close()
        except Exception:
            pass
    return candidates


async def test_mail_connection(account: MailTodoAccount, password: str) -> None:
    await asyncio.to_thread(_fetch_candidates_sync, account, password, 1)


def _bounded_positive_int(value: object, default: int, *, minimum: int = 1, maximum: int = 50) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _bounded_positive_float(value: object, default: float, *, minimum: float = 1.0, maximum: float = 60.0) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


async def _decide_with_ai(candidate: MailCandidate, provider: str) -> MailTodoDecision:
    api_key = _secret_value(settings.OPENROUTER_API_KEY) or _secret_value(settings.ACCOUNTING_OPENROUTER_API_KEY)
    if not api_key:
        return _heuristic_decision(candidate, provider)

    prompt = (
        "You decide whether an email should become a household todo/reminder. "
        "Create a todo only for actionable items the user likely needs to handle, such as bills, appointments, renewals, school/family tasks, account actions, deliveries needing attention, or deadlines. "
        "Do not create todos for ads, newsletters, promotions, receipts with no action required, login alerts with no required action, or generic notifications. "
        "Return strict JSON only with keys: should_create (boolean), title (Chinese, max 80 chars, no source suffix), reason (Chinese, max 80 chars), description (Chinese, max 180 chars).\n\n"
        f"Mailbox source: {provider}\n"
        f"From: {candidate.sender}\n"
        f"Subject: {candidate.subject}\n"
        f"Body preview: {candidate.body_preview[:1200]}"
    )
    try:
        ai_timeout = _bounded_positive_float(settings.MAIL_TODO_AI_TIMEOUT_SECONDS, 8.0, minimum=2.0, maximum=30.0)
        connect_timeout = min(5.0, ai_timeout)
        async with httpx.AsyncClient(timeout=httpx.Timeout(ai_timeout, connect=connect_timeout)) as client:
            response = await client.post(
                f"{settings.OPENROUTER_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": settings.ACCOUNTING_AI_MODEL,
                    "messages": [
                        {"role": "system", "content": "Return JSON only. No markdown."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 240,
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"].strip()
            if content.startswith("```"):
                content = content.strip("`")
                content = content.removeprefix("json").strip()
            data = json.loads(content)
            return MailTodoDecision(
                should_create=bool(data.get("should_create")),
                title=str(data.get("title") or candidate.subject or "处理邮件")[:80],
                reason=str(data.get("reason") or "AI 判断")[:80],
                description=str(data.get("description") or "")[:180],
            )
    except Exception:
        return _heuristic_decision(candidate, provider)


def _heuristic_decision(candidate: MailCandidate, provider: str) -> MailTodoDecision:
    text = f"{candidate.subject} {candidate.body_preview}".lower()
    negative = ["unsubscribe", "newsletter", "promotion", "sale", "折扣", "促销", "广告", "newsletter", "receipt"]
    positive = ["due", "bill", "payment", "action required", "appointment", "renew", "expire", "缴费", "账单", "到期", "预约", "处理", "审核", "确认", "提醒"]
    should = any(word in text for word in positive) and not any(word in text for word in negative)
    return MailTodoDecision(
        should_create=should,
        title=(candidate.subject or "处理邮件")[:80],
        reason="关键词规则判断" if should else "未发现明确待办事项",
        description=f"来自 {candidate.sender}。{candidate.body_preview[:120]}",
    )


def _todo_title(title: str, provider: str) -> str:
    clean = " ".join((title or "处理邮件").split()).strip()[:120]
    suffix = f"（{provider}）"
    return clean if clean.endswith(suffix) else f"{clean}{suffix}"


async def sync_mail_account(db: AsyncSession, account: MailTodoAccount, limit: int = 20, scan_limit: int | None = None) -> MailTodoSyncResult:
    result = MailTodoSyncResult(account_id=account.id)
    if not account.is_enabled:
        result.message = "邮箱账户已停用"
        return result
    try:
        password = decrypt_mail_secret(account.encrypted_password)
        if scan_limit is None:
            scan_limit = _bounded_positive_int(settings.MAIL_TODO_SCAN_LIMIT, 100, minimum=limit, maximum=500)
        candidates = await asyncio.to_thread(_fetch_candidates_sync, account, password, limit, scan_limit)
        processed_new_count = 0
        for candidate in candidates:
            existing = await db.scalar(select(MailTodoMessage).where(
                MailTodoMessage.account_id == account.id,
                MailTodoMessage.message_key == candidate.message_key,
            ))
            if existing:
                continue
            if processed_new_count >= limit:
                break
            result.checked_count += 1
            processed_new_count += 1
            decision = await _decide_with_ai(candidate, account.provider)
            todo_id = None
            if decision.should_create:
                todo = Todo(
                    family_id=account.family_id,
                    title=_todo_title(decision.title, account.provider),
                    description=decision.description or f"来源邮件：{candidate.subject}\n发件人：{candidate.sender}\nAI 原因：{decision.reason}",
                    assigned_to=account.assigned_to,
                    created_by=account.created_by,
                    due_date=None,
                )
                db.add(todo)
                await db.flush()
                todo_id = todo.id
                result.created_count += 1
            else:
                result.skipped_count += 1
            db.add(MailTodoMessage(
                family_id=account.family_id,
                account_id=account.id,
                todo_id=todo_id,
                message_key=candidate.message_key,
                subject=candidate.subject,
                sender=candidate.sender,
                received_at=candidate.received_at,
                should_create_todo=decision.should_create,
                ai_reason=decision.reason,
            ))
        account.last_sync_at = datetime.utcnow()
        account.last_error = None
        account.updated_at = datetime.utcnow()
        await db.flush()
    except Exception as exc:
        result.error_count += 1
        result.message = str(exc)[:255]
        account.last_error = result.message
        account.updated_at = datetime.utcnow()
        await db.flush()
        raise
    return result


async def sync_due_mail_accounts(db: AsyncSession, limit_per_account: int | None = None) -> list[MailTodoSyncResult]:
    if limit_per_account is None:
        limit_per_account = _bounded_positive_int(settings.MAIL_TODO_SCHEDULED_SYNC_LIMIT, 10, maximum=50)
    result = await db.execute(select(MailTodoAccount).where(MailTodoAccount.is_enabled == True))
    accounts = result.scalars().all()
    results: list[MailTodoSyncResult] = []
    for account in accounts:
        try:
            results.append(await sync_mail_account(db, account, limit_per_account))
        except Exception:
            results.append(MailTodoSyncResult(account_id=account.id, error_count=1, message=account.last_error or "同步失败"))
    return results
