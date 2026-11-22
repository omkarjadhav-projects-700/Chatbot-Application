from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from chatbot.api.dependencies import AuthenticatedUser
from chatbot.core.exceptions import RateLimitExceeded, SearchQuotaExceeded, SearchUnavailable
from chatbot.schemas.common import Source
from chatbot.schemas.search import SearchResponse
from chatbot.llm.tools.web_search import WebSearchService
from chatbot.services.chat_service import ChatService

router = APIRouter(prefix="/search", tags=["search"])
_search = WebSearchService()
_chat = ChatService()


@router.get("", response_model=SearchResponse)
async def search_web(
    user: AuthenticatedUser,
    query: str = Query(min_length=2, max_length=1000, description="Search terms"),
    topic: Literal["general", "news", "finance"] | None = Query(default=None),
    time_range: Literal["day", "week", "month", "year"] | None = Query(default=None),
    start_date: date | None = Query(
        default=None, description="Start date (YYYY-MM-DD)"
    ),
    end_date: date | None = Query(
        default=None, description="End date (YYYY-MM-DD)"
    ),
    max_results: int = Query(default=5, ge=1, le=10),
) -> SearchResponse:
    query = query.strip()
    if len(query) < 2:
        raise HTTPException(status_code=422, detail="query must contain at least 2 characters")
    try:
        result = await _search.search(
            query,
            user.identifier,
            topic=topic,
            time_range=time_range,
            max_results=max_results,
            start_date=start_date,
            end_date=end_date,
        )
    except (RateLimitExceeded, SearchQuotaExceeded) as exc:
        raise HTTPException(
            status_code=429, detail=str(exc), headers={"Retry-After": "60"}
        ) from exc
    except SearchUnavailable as exc:
        raise HTTPException(
            status_code=503, detail="Web search is temporarily unavailable"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sources = _chat._valid_sources(result.get("results", []))
    return SearchResponse(
        query=query,
        topic=result["topic"],
        results=[Source(**item) for item in sources],
        start_date=start_date,
        end_date=end_date,
    )
