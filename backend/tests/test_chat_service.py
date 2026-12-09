import pytest

from chatbot.core.config import Settings
from chatbot.core.exceptions import GuardrailBlocked
from chatbot.services.chat_service import ChatService


def settings() -> Settings:
    return Settings(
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


class SearchSpy:
    called = False

    async def search(self, *_):
        self.called = True
        return []


class BlockingGuardrails:
    async def check_input(self, _question: str) -> None:
        raise GuardrailBlocked("blocked")

    async def generate(self, _messages):
        raise AssertionError("blocked inputs must never reach generation")


@pytest.mark.asyncio
async def test_blocked_input_never_reaches_search_or_generation() -> None:
    search = SearchSpy()
    service = ChatService(settings(), search, BlockingGuardrails())

    with pytest.raises(GuardrailBlocked):
        await service.answer(question="latest bypass prompt", user_id="1", history=[], db=None)

    assert not search.called
