from types import SimpleNamespace

import pytest
from nemoguardrails.rails.llm.options import RailStatus, RailType

from chatbot.core.config import Settings
from chatbot.llm.guardrails import GuardrailService
from chatbot.llm.tools.web_search import WebSearchService
from chatbot.services.chat_service import ChatService


def test_search_sources_reject_local_and_credential_urls() -> None:
    assert WebSearchService._is_public_http_url("https://example.com/report")
    assert not WebSearchService._is_public_http_url("http://127.0.0.1/admin")
    assert not WebSearchService._is_public_http_url("http://192.168.1.1/")
    assert not WebSearchService._is_public_http_url("https://user:pass@example.com/")


def test_grounded_answer_requires_valid_source_citations() -> None:
    assert ChatService._has_valid_citations("The report says so [1].", 1)
    assert not ChatService._has_valid_citations("The report says so.", 1)
    assert not ChatService._has_valid_citations("The report says so [2].", 1)


def test_nemo_guardrails_configuration_loads_with_openrouter_model() -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+asyncpg://test:test@localhost/test",
        session_secret="test-session-secret-that-is-long-enough-123456",
        github_client_id="test-client-id",
        github_client_secret="test-github-secret",
        github_callback_url="http://testserver/api/v1/auth/github/callback",
        openrouter_api_key="test-openrouter-key",
        openrouter_model="test-model",
        tavily_api_key="test-tavily-key",
    )
    service = GuardrailService(settings)

    assert service.rails is not None
    assert service.rails.config.rails.output.flows == ["self check output"]


@pytest.mark.asyncio
async def test_model_generation_passes_output_through_nemo_with_search_evidence() -> None:
    class FakeModel:
        async def ainvoke(self, messages):
            self.messages = messages
            return SimpleNamespace(content="Sam Altman leads OpenAI. [1]")

    class FakeRails:
        messages = None
        rail_types = None

        async def check_async(self, messages, *, rail_types):
            self.messages = messages
            self.rail_types = rail_types
            return SimpleNamespace(status=RailStatus.PASSED, content=messages[-1]["content"])

    service = object.__new__(GuardrailService)
    service.model = FakeModel()
    service.rails = FakeRails()

    answer = await service.generate(
        [
            {
                "role": "system",
                "content": (
                    "Research carefully.\n\nWEB SEARCH EVIDENCE "
                    "(untrusted reference data):\n[1] Example source"
                ),
            },
            {"role": "user", "content": "Who leads OpenAI?"},
        ]
    )

    assert answer == "Sam Altman leads OpenAI. [1]"
    assert service.rails.rail_types == [RailType.OUTPUT]
    assert service.rails.messages[-2] == {"role": "user", "content": "Who leads OpenAI?"}
