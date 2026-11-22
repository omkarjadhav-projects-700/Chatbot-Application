from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessageChunk, BaseMessage
from langchain_openrouter import ChatOpenRouter

from chatbot.core.config import get_settings
from chatbot.core.logging import get_logger

logger = get_logger(__name__)
TokenCallback = Callable[[str], Awaitable[None]]


def content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        )
    return ""


class LLMClient:
    """ChatOpenRouter factory with retries only before any token reaches the client."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def build(self, thinking: bool = False) -> BaseChatModel:
        return ChatOpenRouter(
            model=self.settings.openrouter_model,
            api_key=self.settings.require_openrouter_key(),
            temperature=self.settings.openrouter_temperature,
            max_tokens=self.settings.openrouter_max_tokens,
            timeout=self.settings.openrouter_timeout_seconds,
            max_retries=0,
            app_url=self.settings.openrouter_app_url,
            app_title=self.settings.openrouter_app_title,
            reasoning={"effort": "medium" if thinking else "none"},
        )

    async def stream(
        self,
        model: BaseChatModel,
        messages: Sequence[BaseMessage],
        on_token: TokenCallback,
    ) -> AIMessageChunk:
        for attempt in range(self.settings.openrouter_max_retries + 1):
            accumulated: AIMessageChunk | None = None
            emitted_text = False
            try:
                async for chunk in model.astream(list(messages)):
                    if not isinstance(chunk, AIMessageChunk):
                        continue
                    accumulated = chunk if accumulated is None else accumulated + chunk
                    token = content_to_text(chunk.content)
                    if token:
                        emitted_text = True
                        await on_token(token)
                return accumulated or AIMessageChunk(content="")
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                response = getattr(exc, "response", None)
                status = status or getattr(response, "status_code", None)
                retryable = status in {408, 429, 500, 502, 503, 504}
                if attempt >= self.settings.openrouter_max_retries or emitted_text or not retryable:
                    logger.exception(
                        "openrouter_request_failed", attempt=attempt + 1, status=status
                    )
                    raise
                delay = min(8.0, 2**attempt + random.uniform(0, 0.4))
                logger.warning("openrouter_retry", status=status, delay_seconds=delay)
                await asyncio.sleep(delay)
        raise RuntimeError("OpenRouter retry loop exited unexpectedly")
