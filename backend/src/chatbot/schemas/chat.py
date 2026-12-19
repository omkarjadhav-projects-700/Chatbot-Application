from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from chatbot.schemas.common import MessageResponse


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=12000)
    provider: Literal["openrouter", "groq"] = "openrouter"

    @field_validator("content")
    @classmethod
    def non_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value.strip()


class ChatResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
    search_warning: str | None = None


class ProviderOption(BaseModel):
    id: Literal["openrouter", "groq"]
    name: str
    model: str
    available: bool


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def title_is_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Conversation title cannot be blank")
        return value.strip() if value else value


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationList(BaseModel):
    items: list[ConversationSummary]
    limit: int
    offset: int
    total: int


class ConversationDetail(ConversationSummary):
    pass


class MessageList(BaseModel):
    conversation_id: UUID
    items: list[MessageResponse]
    limit: int
    offset: int
    total: int
