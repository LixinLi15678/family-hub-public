"""
OpenRouter HTTP client.

Only called from ai_agent_service; never exposes the API key to the frontend.
"""
from typing import Optional
import time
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

    # Keep the whole backend request below nginx/proxy timeouts. Free OpenRouter
    # models can occasionally hang; fail fast so the API returns a graceful
    # message instead of surfacing a 504 Gateway Time-out.
    deadline = time.monotonic() + settings.OPENROUTER_MODEL_TIMEOUT_SECONDS

    async with httpx.AsyncClient() as client:
        for current_model in models_to_try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            # Bound each model attempt separately. A slow/free endpoint should
            # not consume the entire API request budget before fallbacks can run.
            per_request_timeout = max(
                1.0,
                min(settings.OPENROUTER_MODEL_ATTEMPT_TIMEOUT_SECONDS, remaining),
            )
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
                        "max_tokens": 800,
                        "temperature": 0.2,
                    },
                    timeout=httpx.Timeout(per_request_timeout, connect=min(settings.OPENROUTER_CONNECT_TIMEOUT_SECONDS, per_request_timeout)),
                )
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"].get("content")
                if isinstance(content, str) and content.strip():
                    return content
                last_error = RuntimeError(f"Model {current_model} returned empty content")
                continue
            except (httpx.HTTPStatusError, httpx.RequestError, KeyError, IndexError, TypeError) as exc:
                last_error = exc
                continue

    raise last_error or RuntimeError("All OpenRouter models failed")
