from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from langchain_groq import ChatGroq
from langchain_openrouter import ChatOpenRouter
from nemoguardrails import Guardrails, RailsConfig
from nemoguardrails.integrations.langchain.llm_adapter import LangChainLLMAdapter
from nemoguardrails.rails.llm.options import RailStatus, RailType

from chatbot.core.config import Settings
from chatbot.core.exceptions import GuardrailBlocked


class GuardrailService:
    """Run input and output checks through NVIDIA NeMo Guardrails."""

    def __init__(
        self, settings: Settings, primary_provider: Literal["openrouter", "groq"] = "openrouter"
    ) -> None:
        openrouter_model = ChatOpenRouter(
            model=settings.openrouter_model,
            api_key=settings.require_secret(settings.openrouter_api_key, "OPENROUTER_API_KEY"),
            temperature=0.2,
            max_tokens=settings.model_output_tokens,
            timeout=30,
            max_retries=0,
        )
        groq_model = None
        if settings.groq_configured:
            assert settings.groq_api_key is not None
            groq_model = ChatGroq(
                model=settings.groq_model.strip(),
                api_key=settings.require_secret(settings.groq_api_key, "GROQ_API_KEY"),
                temperature=0.2,
                max_tokens=settings.model_output_tokens,
                timeout=30,
                max_retries=0,
            )
        if primary_provider == "groq" and groq_model is None:
            raise ValueError("Groq is unavailable. Configure GROQ_API_KEY and GROQ_MODEL.")

        primary: Any = groq_model if primary_provider == "groq" else openrouter_model
        fallback = openrouter_model if primary_provider == "groq" else groq_model
        self.model = primary.with_fallbacks([fallback]) if fallback is not None else primary
        config_path = Path(__file__).parent / "guardrails"
        self.rails = Guardrails(
            RailsConfig.from_path(str(config_path)), llm=LangChainLLMAdapter(self.model)
        )

    async def check_input(self, question: str) -> None:
        result = await self.rails.check_async(
            [{"role": "user", "content": question}], rail_types=[RailType.INPUT]
        )
        if result.status == RailStatus.BLOCKED:
            raise GuardrailBlocked("Input was blocked by a safety rail")

    async def generate(self, messages: list[dict[str, Any]]) -> str:
        response = await self.model.ainvoke(messages)
        content: Any = getattr(response, "content", None)
        if isinstance(content, list):
            content = "".join(
                block.get("text", "") if isinstance(block, dict) else str(block)
                for block in content
            )
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("The model returned no response")

        conversation = [
            message
            for message in messages
            if message.get("role") in {"user", "assistant"}
        ]
        checked = await self.rails.check_async(
            [*conversation, {"role": "assistant", "content": content.strip()}],
            rail_types=[RailType.OUTPUT],
        )
        if checked.status == RailStatus.BLOCKED:
            raise GuardrailBlocked("The response was blocked by an output safety rail")
        if checked.status == RailStatus.MODIFIED:
            content = checked.content
        if not isinstance(content, str) or not content.strip():
            raise GuardrailBlocked("Output checks did not approve a usable response")
        return content.strip()
