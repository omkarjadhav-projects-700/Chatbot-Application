from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from chatbot.core.config import Settings, get_settings
from chatbot.core.exceptions import SearchUnavailable
from chatbot.core.rate_limit import consume_bucket


class WebSearchService:
    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None):
        self.settings = settings or get_settings()
        self.client = client

    async def search(self, query: str, user_id: str, db: AsyncSession) -> list[dict[str, str]]:
        await consume_bucket(
            db,
            scope="search-user-day",
            subject=user_id,
            limit=self.settings.searches_per_user_day,
            daily=True,
            privacy_key=self.settings.require_secret(
                self.settings.session_secret, "SESSION_SECRET"
            ),
        )
        await consume_bucket(
            db,
            scope="search-global-day",
            subject="global",
            limit=self.settings.searches_global_day,
            daily=True,
            privacy_key=self.settings.require_secret(
                self.settings.session_secret, "SESSION_SECRET"
            ),
        )
        await db.commit()
        payload = {
            "api_key": self.settings.require_secret(self.settings.tavily_api_key, "TAVILY_API_KEY"),
            "query": query[:1000],
            "topic": "general",
            "search_depth": "basic",
            "max_results": self.settings.tavily_max_results,
            "include_answer": False,
            "include_raw_content": False,
        }
        try:
            if self.client is not None:
                response = await self.client.post("https://api.tavily.com/search", json=payload)
                response.raise_for_status()
                data = response.json()
            else:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    response = await client.post("https://api.tavily.com/search", json=payload)
                    response.raise_for_status()
                    data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SearchUnavailable("Web search is temporarily unavailable") from exc

        raw_results = data.get("results", []) if isinstance(data, dict) else []
        if not isinstance(raw_results, list):
            return []
        sources: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not self._is_public_http_url(url) or url in seen:
                continue
            seen.add(url)
            source = {
                "title": str(item.get("title") or "Source")[:300],
                "url": url[:2000],
                "snippet": str(item.get("content") or "")[:1800],
            }
            published = item.get("published_date")
            if published:
                source["published_date"] = str(published)[:80]
            sources.append(source)
        return sources

    @staticmethod
    def _is_public_http_url(url: str) -> bool:
        try:
            parsed = urlparse(url)
            hostname = parsed.hostname
        except ValueError:
            return False
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or hostname.lower() == "localhost"
            or hostname.lower().endswith((".localhost", ".local", ".internal"))
        ):
            return False
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            return True
        return address.is_global
