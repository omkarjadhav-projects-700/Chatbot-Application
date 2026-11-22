from uuid import UUID

from pydantic import Field

from chatbot.schemas.common import APIModel, Source


class ThreadSummary(APIModel):
    id: UUID
    name: str
    created_at: str | None = None


class ThreadListResponse(APIModel):
    items: list[ThreadSummary]
    limit: int
    offset: int


class ThreadMessage(APIModel):
    id: UUID
    role: str
    content: str
    created_at: str | None = None
    sources: list[Source] = Field(default_factory=list)


class ThreadMessagesResponse(APIModel):
    thread_id: UUID
    items: list[ThreadMessage]
    limit: int
    offset: int


class ThreadDetail(APIModel):
    id: UUID
    name: str
    created_at: str | None = None
