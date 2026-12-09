from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Source(BaseModel):
    title: str = Field(max_length=300)
    url: str = Field(max_length=2000)
    snippet: str = Field(max_length=1800)
    published_date: str | None = Field(default=None, max_length=80)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: str
    content: str
    sources: list[Source]
    created_at: datetime
