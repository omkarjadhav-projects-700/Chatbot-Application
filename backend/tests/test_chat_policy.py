from chatbot.services.chat_service import needs_web_search


def test_greetings_do_not_trigger_search() -> None:
    assert not needs_web_search("Hi!")
    assert not needs_web_search("Thanks")


def test_factual_and_ambiguous_questions_trigger_search() -> None:
    assert needs_web_search("Who won the 2026 World Cup?")
    assert needs_web_search("Can you tell me about deep sea creatures?")


def test_pure_creative_requests_can_skip_search() -> None:
    assert not needs_web_search("Write a poem about a moonlit forest")
    assert needs_web_search("Write a poem about today's election results")
