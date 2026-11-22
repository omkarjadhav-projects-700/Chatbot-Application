from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text

from chatbot.core.database import get_engine
from chatbot.core.exceptions import RateLimitExceeded, SearchQuotaExceeded


class DatabaseRateLimiter:
    """Cross-worker, per-user per-minute rate limiting backed by PostgreSQL."""

    async def consume(self, user_id: str, scope: str, limit: int) -> int:
        bucket = datetime.now(UTC).replace(second=0, microsecond=0)
        statement = text(
            """
            INSERT INTO api_rate_limits (user_id, scope, bucket_start, request_count)
            VALUES (:user_id, :scope, :bucket_start, 1)
            ON CONFLICT (user_id, scope, bucket_start)
            DO UPDATE SET request_count = api_rate_limits.request_count + 1
            WHERE api_rate_limits.request_count < :limit
            RETURNING request_count
            """
        )
        async with get_engine().begin() as connection:
            result = await connection.execute(
                statement,
                {"user_id": user_id[:255], "scope": scope, "bucket_start": bucket, "limit": limit},
            )
            count = result.scalar_one_or_none()
        if count is None:
            raise RateLimitExceeded(f"Too many {scope} requests. Try again in the next minute.")
        return int(count)


class SearchQuota:
    """Atomic per-user daily search quota, enforced consistently across app workers."""

    def __init__(
        self,
        daily_limit: int,
        timezone: str = "UTC",
        global_daily_limit: int | None = None,
    ) -> None:
        self.daily_limit = daily_limit
        self.timezone = timezone
        self.global_daily_limit = global_daily_limit

    async def consume(self, user_id: str) -> int:
        statement = text(
            """
            INSERT INTO search_usage (user_id, usage_date, search_count)
            VALUES (:user_id, (CURRENT_TIMESTAMP AT TIME ZONE :timezone)::date, 1)
            ON CONFLICT (user_id, usage_date)
            DO UPDATE SET search_count = search_usage.search_count + 1
            WHERE search_usage.search_count < :daily_limit
            RETURNING search_count
            """
        )
        async with get_engine().begin() as connection:
            result = await connection.execute(
                statement,
                {
                    "user_id": user_id[:255],
                    "daily_limit": self.daily_limit,
                    "timezone": self.timezone,
                },
            )
            count = result.scalar_one_or_none()
            if count is None:
                raise SearchQuotaExceeded(
                    f"Your daily web-search limit ({self.daily_limit}) was reached."
                )
            if self.global_daily_limit is not None:
                global_result = await connection.execute(
                    statement,
                    {
                        "user_id": "__global__",
                        "daily_limit": self.global_daily_limit,
                        "timezone": self.timezone,
                    },
                )
                global_count = global_result.scalar_one_or_none()
                if global_count is None:
                    # Raised inside the transaction so the user's counter is rolled back too.
                    raise SearchQuotaExceeded(
                        "The application's daily web-search budget has been reached."
                    )
        return int(count)
