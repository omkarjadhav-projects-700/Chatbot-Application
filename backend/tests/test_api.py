import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest

from chatbot.core.security import create_csrf_token, hash_token
from chatbot.db.models import Conversation, OAuthTransaction, User


@pytest.mark.asyncio
async def test_auth_session_and_csrf_protected_conversation_flow(test_client) -> None:
    client, user_id, session_token, _ = test_client
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == user_id

    denied = await client.post("/api/v1/conversations", json={"title": "Research"})
    assert denied.status_code == 403

    csrf = create_csrf_token(session_token, "test-session-secret-that-is-long-enough-123456")
    created = await client.post(
        "/api/v1/conversations",
        json={"title": "Research"},
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201
    conversation_id = created.json()["id"]

    response = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "Hi"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201
    assert response.json()["assistant_message"]["content"] == "A checked answer."

    messages = await client.get(f"/api/v1/conversations/{conversation_id}/messages")
    assert messages.status_code == 200
    assert [item["role"] for item in messages.json()["items"]] == ["user", "assistant"]

    deleted = await client.delete(
        f"/api/v1/conversations/{conversation_id}", headers={"X-CSRF-Token": csrf}
    )
    assert deleted.status_code == 204
    missing = await client.get(f"/api/v1/conversations/{conversation_id}")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_rest_validation_and_not_found_response_shape(test_client) -> None:
    client, _, _, _ = test_client
    invalid_limit = await client.get("/api/v1/conversations?limit=0")
    assert invalid_limit.status_code == 422
    assert invalid_limit.json()["error"]["code"] == "validation_error"

    missing = await client.get("/api/v1/conversations/not-a-uuid")
    assert missing.status_code == 422


@pytest.mark.asyncio
async def test_request_logs_are_structured_and_omit_query_strings(test_client, capsys) -> None:
    client, _, _, _ = test_client

    response = await client.get("/health/live?token=must-not-be-logged")

    assert response.status_code == 200
    log_line = capsys.readouterr().out.strip().splitlines()[-1]
    event = json.loads(log_line)
    assert event["event"] == "request_completed"
    assert event["method"] == "GET"
    assert event["path"] == "/health/live"
    assert event["status_code"] == 200
    assert "must-not-be-logged" not in log_line


@pytest.mark.asyncio
async def test_github_login_creates_pkce_authorization_request(test_client) -> None:
    client, _, _, _ = test_client
    response = await client.get("/api/v1/auth/github/login", follow_redirects=False)
    assert response.status_code == 302
    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"]
    assert len(query["code_challenge"][0]) == 43
    assert len(query["state"][0]) >= 20
    assert response.cookies.get("oauth_state") == query["state"][0]
    assert "httponly" in response.headers["set-cookie"].lower()


@pytest.mark.asyncio
async def test_oauth_callback_rejects_state_not_bound_to_browser(test_client) -> None:
    client, _, _, factory = test_client
    state = "attacker-controlled-state-with-sufficient-length"
    async with factory() as db:
        db.add(
            OAuthTransaction(
                state_hash=hash_token(state),
                code_verifier="stored-pkce-verifier",
                expires_at=datetime.now(UTC) + timedelta(minutes=5),
            )
        )
        await db.commit()

    response = await client.get(
        "/api/v1/auth/github/callback", params={"code": "attacker-code", "state": state}
    )

    assert response.status_code == 400
    assert response.json()["error"]["message"] == "OAuth state validation failed"


@pytest.mark.asyncio
async def test_conversation_ownership_and_session_revocation(test_client) -> None:
    client, _, session_token, factory = test_client
    other_conversation_id = uuid4()
    async with factory() as db:
        db.add(User(id="98765", username="other-user"))
        db.add(
            Conversation(
                id=other_conversation_id,
                user_id="98765",
                title="Private notes",
            )
        )
        await db.commit()

    response = await client.get(f"/api/v1/conversations/{other_conversation_id}")
    assert response.status_code == 404

    csrf = create_csrf_token(session_token, "test-session-secret-that-is-long-enough-123456")
    signed_out = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert signed_out.status_code == 204
    assert (await client.get("/api/v1/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_cookie_authenticated_write_rejects_foreign_origin(test_client) -> None:
    client, _, session_token, _ = test_client
    csrf = create_csrf_token(session_token, "test-session-secret-that-is-long-enough-123456")
    response = await client.post(
        "/api/v1/conversations",
        json={},
        headers={"X-CSRF-Token": csrf, "Origin": "https://attacker.example"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
