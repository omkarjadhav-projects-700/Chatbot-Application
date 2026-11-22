from uuid import UUID

from pydantic import Field, field_validator

from chatbot.schemas.common import APIModel, Source


class ChatRequest(APIModel):
    message: str = Field(min_length=1, max_length=12000)
    thread_id: UUID | None = None
    thinking: bool = False
    web_search: bool = True

    @field_validator("message")
    @classmethod
    def non_blank_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message cannot be blank")
        return value.strip()


class ChatResponse(APIModel):
    thread_id: UUID
    answer: str
    sources: list[Source] = Field(default_factory=list)
    search_warning: str | None = None
