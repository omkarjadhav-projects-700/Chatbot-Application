from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import chatbot.core.rate_limit as rate_limit
from chatbot.db.models import Base, RateLimitBucket


@pytest.mark.asyncio
async def test_expired_rate_limit_buckets_are_pruned(monkeypatch) -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(rate_limit, "_last_cleanup_at", 0.0, raising=False)

    async with factory() as db:
        old_window = (datetime.now(UTC) - timedelta(days=3)).replace(second=0, microsecond=0)
        db.add(
            RateLimitBucket(
                scope="chat-user-minute",
                subject_hash="old-subject",
                window_start=old_window,
                count=1,
            )
        )
        await db.commit()

        await rate_limit.consume_bucket(
            db,
            scope="chat-user-minute",
            subject="current-subject",
            limit=10,
            privacy_key="test-secret",
        )
        await db.commit()

        rows = (await db.scalars(select(RateLimitBucket))).all()
        assert len(rows) == 1
        assert rows[0].count == 1

    await engine.dispose()
