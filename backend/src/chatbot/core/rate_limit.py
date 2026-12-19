from __future__ import annotations

import asyncio
import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from time import monotonic

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from chatbot.core.exceptions import RateLimitExceeded
from chatbot.db.models import RateLimitBucket

_CLEANUP_INTERVAL_SECONDS = 3600.0
_last_cleanup_at = 0.0
_cleanup_lock = asyncio.Lock()


def _digest(value: str, privacy_key: str | None) -> str:
    raw = value.encode("utf-8")
    if privacy_key:
        return hmac.new(privacy_key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return hashlib.sha256(raw).hexdigest()


async def consume_bucket(
    db: AsyncSession,
    *,
    scope: str,
    subject: str,
    limit: int,
    daily: bool = False,
    privacy_key: str | None = None,
) -> None:
    global _last_cleanup_at
    now = datetime.now(UTC)
    current_time = monotonic()
    if current_time - _last_cleanup_at >= _CLEANUP_INTERVAL_SECONDS:
        async with _cleanup_lock:
            current_time = monotonic()
            if current_time - _last_cleanup_at >= _CLEANUP_INTERVAL_SECONDS:
                await db.execute(
                    delete(RateLimitBucket).where(
                        RateLimitBucket.window_start < now - timedelta(days=2)
                    )
                )
                _last_cleanup_at = current_time

    if daily:
        window_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        retry_after = int((window_start + timedelta(days=1) - now).total_seconds())
    else:
        window_start = now.replace(second=0, microsecond=0)
        retry_after = int(60 - now.second)

    table = RateLimitBucket.__table__
    values = {
        "scope": scope,
        "subject_hash": _digest(subject, privacy_key),
        "window_start": window_start,
        "count": 1,
    }
    dialect = db.bind.dialect.name if db.bind is not None else ""
    insert = (
        pg_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
    )
    if insert is not None:
        statement = insert(table).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=["scope", "subject_hash", "window_start"],
            set_={"count": table.c.count + 1},
        ).returning(table.c.count)
        count = (await db.execute(statement)).scalar_one()
    else:
        row = await db.get(RateLimitBucket, (scope, values["subject_hash"], window_start))
        if row is None:
            row = RateLimitBucket(**values)
            db.add(row)
            count = 1
        else:
            row.count += 1
            count = row.count
        await db.flush()

    if count > limit:
        raise RateLimitExceeded("Request limit exceeded. Please try again later.", retry_after)
