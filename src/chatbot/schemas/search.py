from datetime import date
from typing import Literal

from pydantic import Field

from chatbot.schemas.common import APIModel, Source


class SearchResponse(APIModel):
    query: str
    topic: Literal["general", "news", "finance"]
    results: list[Source] = Field(default_factory=list)
    start_date: date | None = None
    end_date: date | None = None
