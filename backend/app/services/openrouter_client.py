"""
OpenRouter HTTP client.

Only called from ai_agent_service; never exposes the API key to the frontend.
"""
from typing import Optional
import httpx

from app.config import settings


async def chat_completion(messages: list[dict], model: Optional[str] = None) -> str:
    """
    Send a chat completion request to OpenRouter.
    Tries the primary model then each fallback in order.
    Raises ValueError if OPENROUTER_API_KEY is not configured.
    Raises the last httpx/model error if all models fail.
    """
    if not settings.OPENROUTER_API_KEY:
        raise ValueError(
            "OPENROUTER_API_KEY is not configured. "
            "Set it in the backend .env file."
        )

    primary = model or settings.AI_AGENT_MODEL
    models_to_try = [primary] + list(settings.AI_AGENT_FALLBACK_MODELS)

    last_error: Optional[Exception] = None

    async with httpx.AsyncClient(timeout=60.0) as client:
        for current_model in models_to_try:
            try:
                response = await client.post(
                    f"{settings.OPENROUTER_BASE_URL}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://family-hub",
                        "X-Title": "Family Hub AI Agent",
                    },
                    json={
                        "model": current_model,
                        "messages": messages,
                    },
                )
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]
            except (httpx.HTTPStatusError, httpx.RequestError, KeyError, IndexError) as exc:
                last_error = exc
                continue

    raise last_error or RuntimeError("All OpenRouter models failed")
