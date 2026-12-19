from chatbot.core.security import (
    create_csrf_token,
    create_pkce_pair,
    create_session_token,
    hash_token,
    verify_csrf_token,
    verify_oauth_state,
)


def test_pkce_pair_uses_s256_and_verifier_is_not_the_challenge() -> None:
    verifier, challenge = create_pkce_pair()

    assert len(verifier) >= 43
    assert len(challenge) == 43
    assert verifier != challenge


def test_oauth_state_comparison_accepts_only_the_expected_value() -> None:
    assert verify_oauth_state("expected-state", "expected-state")
    assert not verify_oauth_state("expected-state", "attacker-state")


def test_session_token_is_random_and_only_stored_as_a_digest() -> None:
    first = create_session_token()
    second = create_session_token()

    assert first != second
    assert len(hash_token(first)) == 64
    assert first not in hash_token(first)


def test_csrf_token_is_bound_to_session_and_secret() -> None:
    token = create_csrf_token("session-a", "secret-value")

    assert verify_csrf_token("session-a", "secret-value", token)
    assert not verify_csrf_token("session-b", "secret-value", token)
    assert not verify_csrf_token("session-a", "other-secret", token)
