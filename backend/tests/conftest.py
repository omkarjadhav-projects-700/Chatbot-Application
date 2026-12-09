from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from chatbot.core.config import Settings
from chatbot.core.security import create_session_token, hash_token
from chatbot.db.database import get_db
from chatbot.db.models import Base, Session, User
from chatbot.main import create_app


class FakeChatService:
    async def answer(self, **_: Any) -> dict[str, Any]:
        return {"answer": "A checked answer.", "sources": [], "search_warning": None}


@pytest_asyncio.fixture
async def test_client() -> AsyncIterator[tuple[AsyncClient, str, str, Any]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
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
    session_token = create_session_token()
    user_id = "12345"
    async with factory() as db:
        db.add(User(id=user_id, username="test-user"))
        db.add(
            Session(
                token_hash=hash_token(session_token),
                user_id=user_id,
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        await db.commit()

    async def override_db() -> AsyncIterator[Any]:
        async with factory() as db:
            yield db

    app = create_app(settings, FakeChatService(), check_database=False)
    app.dependency_overrides[get_db] = override_db
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            client.cookies.set("chatbot_session", session_token)
            yield client, user_id, session_token, factory
    await engine.dispose()
