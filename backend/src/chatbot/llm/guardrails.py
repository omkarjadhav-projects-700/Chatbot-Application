from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_openrouter import ChatOpenRouter
from nemoguardrails import Guardrails, RailsConfig
from nemoguardrails.integrations.langchain.llm_adapter import LangChainLLMAdapter
from nemoguardrails.rails.llm.options import RailStatus, RailType

from chatbot.core.config import Settings
from chatbot.core.exceptions import GuardrailBlocked


class GuardrailService:
    """Run input and output checks through NVIDIA NeMo Guardrails."""

    def __init__(self, settings: Settings) -> None:
        model = ChatOpenRouter(
            model=settings.openrouter_model,
            api_key=settings.require_secret(settings.openrouter_api_key, "OPENROUTER_API_KEY"),
            temperature=0.2,
            max_tokens=2048,
            timeout=60,
            max_retries=1,
        )
        config_path = Path(__file__).parent / "guardrails"
        self.rails = Guardrails(
            RailsConfig.from_path(str(config_path)), llm=LangChainLLMAdapter(model)
        )

    async def check_input(self, question: str) -> None:
        result = await self.rails.check_async(
            [{"role": "user", "content": question}], rail_types=[RailType.INPUT]
        )
        if result.status == RailStatus.BLOCKED:
            raise GuardrailBlocked("Input was blocked by a safety rail")

    async def generate(self, messages: list[dict[str, Any]]) -> str:
        response: Any = await self.rails.generate_async(
            messages=messages, options={"rails": ["output"]}
        )
        if isinstance(response, dict):
            content = response.get("content")
        elif getattr(response, "response", None):
            content = response.response[0].get("content")
        else:
            content = None
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("NeMo Guardrails returned no checked response")
        return content.strip()
