"""Accounting-specific AI helpers.

Uses a separate OpenRouter API key from the general Family Hub AI Agent. The service is
conservative: it only returns category suggestions and never creates expenses directly.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterable, Optional

import httpx

from app.config import settings
from app.models.expense import ExpenseCategory


@dataclass
class AccountingCategorySuggestion:
    category_id: Optional[int]
    confidence: float
    reason: str


class AccountingAiService:
    """Classify imported accounting rows using the accounting-only OpenRouter key."""

    def __init__(self) -> None:
        self.api_key = settings.ACCOUNTING_OPENROUTER_API_KEY
        self.model = settings.ACCOUNTING_AI_MODEL
        self.timeout = settings.ACCOUNTING_AI_REQUEST_TIMEOUT_SECONDS

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.model)

    async def suggest_category(
        self,
        *,
        merchant: Optional[str],
        description: Optional[str],
        provider_category: Optional[str],
        categories: Iterable[ExpenseCategory],
    ) -> Optional[AccountingCategorySuggestion]:
        if not self.is_configured:
            return None

        category_payload = [
            {
                "id": category.id,
                "name": category.name,
                "type": category.type,
                "is_big_expense": category.is_big_expense,
                "parent_id": category.parent_id,
            }
            for category in categories
        ]
        if not category_payload:
            return None

        prompt = {
            "task": "Classify one household expense transaction into exactly one existing category.",
            "rules": [
                "Return JSON only, no markdown.",
                "Choose one category_id from categories. Do not invent categories.",
                "Use a confidence between 0 and 1.",
                "If uncertain, still choose the best fallback category with low confidence.",
            ],
            "transaction": {
                "merchant": merchant,
                "description": description,
                "provider_category": provider_category,
            },
            "categories": category_payload,
            "response_schema": {"category_id": "number|null", "confidence": "number", "reason": "string"},
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://family-hub.local",
                        "X-Title": "Family Hub Accounting Import",
                    },
                    json={
                        "model": self.model,
                        "messages": [
                            {"role": "system", "content": "You are a conservative expense classifier for a family accounting app."},
                            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                        ],
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                    },
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                data = json.loads(content)
        except Exception:
            return None

        category_ids = {category.id for category in categories}
        category_id = data.get("category_id")
        try:
            category_id = int(category_id) if category_id is not None else None
        except (TypeError, ValueError):
            category_id = None
        if category_id not in category_ids:
            category_id = None
        try:
            confidence = float(data.get("confidence") or 0)
        except (TypeError, ValueError):
            confidence = 0
        confidence = max(0.0, min(1.0, confidence))
        reason = str(data.get("reason") or "AI 分类建议")[:255]
        return AccountingCategorySuggestion(category_id=category_id, confidence=confidence, reason=reason)
