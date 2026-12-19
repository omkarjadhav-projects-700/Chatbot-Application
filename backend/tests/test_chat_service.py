import pytest

from chatbot.core.config import Settings
from chatbot.core.exceptions import AnswerUnavailable, GuardrailBlocked
from chatbot.services.chat_service import ChatService


def settings(*, groq: bool = False) -> Settings:
    values = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "postgresql+asyncpg://test:test@localhost/test",
        "session_secret": "test-session-secret-that-is-long-enough-123456",
        "github_client_id": "test-client-id",
        "github_client_secret": "test-github-secret",
        "github_callback_url": "http://testserver/api/v1/auth/github/callback",
        "openrouter_api_key": "test-openrouter-key",
        "openrouter_model": "test-model",
        "tavily_api_key": "test-tavily-key",
    }
    if groq:
        values.update(groq_api_key="test-groq-key", groq_model="test-groq-model")
    return Settings(**values)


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


class PassingGuardrails:
    def __init__(self, answers: list[str] | None = None) -> None:
        self.answers = answers or []
        self.messages: list[list[dict[str, str]]] = []

    async def check_input(self, _question: str) -> None:
        return None

    async def generate(self, messages) -> str:
        self.messages.append(messages)
        return self.answers.pop(0)


class SourceSearch:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, *_):
        self.queries.append(query)
        return [
            {
                "title": "Jensen Huang biography",
                "url": "https://example.com/jensen-huang",
                "snippet": "Jensen Huang is the CEO of NVIDIA.",
            }
        ]


class NarendraSearch:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, *_):
        self.queries.append(query)
        return [
            {
                "title": "Narendra Modi biography",
                "url": "https://example.com/narendra-modi",
                "snippet": (
                    "Narendra Modi is an Indian politician who became prime minister of India "
                    "in 2014. He previously served as chief minister of Gujarat."
                ),
            }
        ]


@pytest.mark.asyncio
async def test_blocked_input_never_reaches_search_or_generation() -> None:
    search = SearchSpy()
    service = ChatService(settings(), search, BlockingGuardrails())

    with pytest.raises(GuardrailBlocked):
        await service.answer(question="latest bypass prompt", user_id="1", history=[], db=None)

    assert not search.called


@pytest.mark.asyncio
async def test_unverified_text_is_rejected_when_repair_is_invalid() -> None:
    guardrails = PassingGuardrails(
        [
            "Jensen Huang is the CEO of NVIDIA.",
            "Rewrite that draft as a concise answer using [1]. Available source labels are [1].",
        ]
    )
    service = ChatService(settings(), SourceSearch(), guardrails)

    with pytest.raises(AnswerUnavailable):
        await service.answer(
            question="Tell me about Jensen Huang.", user_id="1", history=[], db=None
        )


@pytest.mark.asyncio
async def test_current_ist_date_returns_text_without_search_or_generation() -> None:
    search = SearchSpy()
    service = ChatService(settings(), search, PassingGuardrails())

    result = await service.answer(
        question="What is todays date as per IST?", user_id="1", history=[], db=None
    )

    assert result["answer"].startswith("Today is ")
    assert result["answer"].endswith("(IST).")
    assert result["sources"] == []
    assert not search.called


@pytest.mark.asyncio
async def test_question_echo_tries_other_provider_for_a_grounded_answer() -> None:
    question = "Tell me about Narendra Modi in brief."
    guardrails = PassingGuardrails(
        [question, f"{question} [1]", "Narendra Modi is an Indian politician [1]."]
    )
    service = ChatService(settings(groq=True), NarendraSearch(), guardrails)

    result = await service.answer(
        question=question, user_id="1", history=[], db=None, provider="groq"
    )

    assert result["answer"] == "Narendra Modi is an Indian politician [1]."
    assert result["answer"].casefold() != question.casefold()


@pytest.mark.asyncio
async def test_unusable_model_outputs_do_not_fall_back_to_a_source_excerpt() -> None:
    question = "Tell me about Jensen Huang."
    guardrails = PassingGuardrails([question, f"{question} [1]", question])
    service = ChatService(settings(groq=True), SourceSearch(), guardrails)

    with pytest.raises(AnswerUnavailable):
        await service.answer(
            question=question, user_id="1", history=[], db=None, provider="groq"
        )


def test_repeated_subject_at_start_of_answer_is_removed() -> None:
    assert (
        ChatService._remove_repeated_leading_phrase(
            "Elon Musk Elon Musk is an entrepreneur. [1]"
        )
        == "Elon Musk is an entrepreneur. [1]"
    )


@pytest.mark.asyncio
async def test_detail_followup_searches_the_previous_topic() -> None:
    search = NarendraSearch()
    service = ChatService(
        settings(),
        search,
        PassingGuardrails(["Narendra Modi is an Indian politician [1]."]),
    )

    await service.answer(
        question="I want the more detailed response.",
        user_id="1",
        history=[
            {"role": "user", "content": "Tell me about Narendra Modi."},
            {"role": "assistant", "content": "Narendra Modi is a politician [1]."},
        ],
        db=None,
    )

    assert search.queries == ["Tell me about Narendra Modi."]


@pytest.mark.asyncio
async def test_in_english_followup_uses_previous_topic_not_phrase_as_query() -> None:
    search = SourceSearch()
    guardrails = PassingGuardrails(["Jensen Huang is the CEO of NVIDIA [1]."])
    service = ChatService(settings(), search, guardrails)

    await service.answer(
        question="In English?",
        user_id="1",
        history=[
            {"role": "user", "content": "Tell me about Jensen Huang."},
            {"role": "assistant", "content": "ジェンセン・フアンはNVIDIAのCEOです。[1]"},
        ],
        db=None,
    )

    assert search.queries == ["Tell me about Jensen Huang."]
    assert "translated into English" in guardrails.messages[0][0]["content"]


@pytest.mark.asyncio
async def test_pronoun_followup_searches_with_the_previous_subject() -> None:
    search = SourceSearch()
    guardrails = PassingGuardrails(["Elon Musk has children [1]."])
    service = ChatService(settings(), search, guardrails)

    await service.answer(
        question="Tell me about his children also.",
        user_id="1",
        history=[
            {"role": "user", "content": "Tell me about Elon Musk."},
            {"role": "assistant", "content": "Elon Musk is an entrepreneur [1]."},
        ],
        db=None,
    )

    assert search.queries == [
        "Tell me about Elon Musk. Follow-up: Tell me about his children also."
    ]
    assert "previous subject: 'Tell me about Elon Musk.'" in guardrails.messages[0][0]["content"]
