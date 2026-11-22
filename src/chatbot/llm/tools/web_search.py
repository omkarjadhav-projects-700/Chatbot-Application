from __future__ import annotations

import copy
import json
import os
import re
from datetime import date
from typing import Any, Literal

from cachetools import TTLCache
from langchain_core.tools import StructuredTool
from langchain_tavily import TavilySearch

from chatbot.core.config import get_settings
from chatbot.core.exceptions import SearchQuotaExceeded, SearchUnavailable
from chatbot.core.logging import get_logger
from chatbot.core.rate_limit import DatabaseRateLimiter, SearchQuota

logger = get_logger(__name__)
Topic = Literal["general", "news", "finance"]


class WebSearchService:
    """Tavily search with validated inputs, per-user quota, and bounded caching."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._cache: TTLCache[str, dict[str, Any]] = TTLCache(
            maxsize=512, ttl=self.settings.tavily_cache_ttl_seconds
        )
        self._quota = SearchQuota(
            self.settings.search_daily_limit,
            self.settings.app_timezone,
            self.settings.search_global_daily_limit,
        )
        self._rate_limiter = DatabaseRateLimiter()

    @staticmethod
    def infer_topic(query: str) -> Topic:
        value = query.casefold()
        finance_terms = (
            "stock", "share price", "financial results", "earnings", "market cap",
            "quarterly results", "nifty", "sensex", "bond yield", "repo rate",
            "mutual fund", "ipo", "inflation", "gdp", "budget", "market index",
        )
        if any(term in value for term in finance_terms):
            return "finance"
        news_terms = (
            "news", "breaking", "election", "politics", "war", "sports result",
            "who won", "current events", "headline", "announced", "announcement",
            "press release", "government update", "minister",
        )
        if any(term in value for term in news_terms):
            return "news"
        return "general"

    @staticmethod
    def infer_time_range(query: str) -> str | None:
        value = query.casefold()
        if any(term in value for term in ("today", "breaking", "last 24 hours")):
            return "day"
        if any(term in value for term in ("this week", "last week", "yesterday")):
            return "week"
        if any(term in value for term in ("this month", "last month")):
            return "month"
        return None

    def _tool(self, topic: Topic, time_range: str | None, max_results: int) -> TavilySearch:
        api_key = self.settings.require_tavily_key()
        os.environ["TAVILY_API_KEY"] = api_key
        kwargs: dict[str, Any] = {
            "max_results": max_results,
            "search_depth": self.settings.tavily_search_depth,
            "topic": topic,
            "include_answer": False,
            "include_raw_content": False,
        }
        if time_range:
            kwargs["time_range"] = time_range
        return TavilySearch(**kwargs)

    @staticmethod
    def _cache_key(
        query: str,
        topic: Topic,
        time_range: str | None,
        max_results: int,
        start_date: date | None,
        end_date: date | None,
    ) -> str:
        normalized = re.sub(r"\s+", " ", query).strip().casefold()
        return (
            f"{topic}|{time_range or ''}|{start_date or ''}|{end_date or ''}|"
            f"{max_results}|{normalized}"
        )

    async def search(
        self,
        query: str,
        user_id: str,
        *,
        topic: Topic | None = None,
        time_range: str | None = None,
        max_results: int | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> dict[str, Any]:
        clean = query.strip()
        if not clean or len(clean) > 1000:
            raise ValueError("Search query must contain 1 to 1000 characters")
        selected_topic = topic or self.infer_topic(clean)
        selected_time_range = (
            time_range
            if time_range is not None
            else None if start_date or end_date else self.infer_time_range(clean)
        )
        if selected_time_range not in {None, "day", "week", "month", "year"}:
            raise ValueError("time_range must be day, week, month, year, or omitted")
        if start_date and end_date and start_date > end_date:
            raise ValueError("start_date cannot be later than end_date")
        if (start_date or end_date) and selected_time_range:
            raise ValueError("Use either exact start/end dates or a relative time_range, not both")
        result_count = max(1, min(max_results or self.settings.tavily_max_results, 10))

        await self._rate_limiter.consume(
            user_id, "search", self.settings.search_requests_per_minute
        )

        cache_key = self._cache_key(
            clean, selected_topic, selected_time_range, result_count, start_date, end_date
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return copy.deepcopy(cached)

        # Count provider searches, not cache hits, against the daily Tavily allowance.
        await self._quota.consume(user_id)
        tool_input: dict[str, Any] = {"query": clean}
        if start_date:
            tool_input["start_date"] = start_date.isoformat()
        if end_date:
            tool_input["end_date"] = end_date.isoformat()
        try:
            result = await self._tool(
                selected_topic, selected_time_range, result_count
            ).ainvoke(tool_input)
        except Exception as exc:
            logger.exception("tavily_search_failed", topic=selected_topic)
            raise SearchUnavailable("Tavily search failed or is unavailable") from exc
        if not isinstance(result, dict):
            raise SearchUnavailable("Tavily returned an unexpected response")
        raw = result.get("results", [])
        normalized = {
            "query": clean,
            "topic": selected_topic,
            "results": raw if isinstance(raw, list) else [],
            "response_time": result.get("response_time"),
        }
        self._cache[cache_key] = copy.deepcopy(normalized)
        return normalized

    def as_tool(self, user_id: str) -> StructuredTool:
        async def run_search(query: str) -> str:
            """Search Tavily for additional factual evidence and return source URLs."""
            data = await self.search(query, user_id)
            return json.dumps(data, ensure_ascii=False)

        return StructuredTool.from_function(
            coroutine=run_search,
            name="web_search",
            description=(
                "Search the public web for an additional factual detail not covered by the "
                "provided numbered sources. Return titles, URLs, snippets, and published dates."
            ),
        )
