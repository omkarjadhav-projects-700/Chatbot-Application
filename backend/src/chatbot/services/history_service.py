from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from chatbot.db.models import Conversation, Message


class HistoryService:
    async def list_conversations(
        self, db: AsyncSession, user_id: str, limit: int, offset: int
    ) -> tuple[list[Conversation], int]:
        total = await db.scalar(
            select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)
        )
        result = await db.scalars(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.all()), int(total or 0)

    async def get_conversation(
        self, db: AsyncSession, user_id: str, conversation_id: uuid.UUID
    ) -> Conversation | None:
        return await db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )

    async def list_messages(
        self,
        db: AsyncSession,
        user_id: str,
        conversation_id: uuid.UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Message], int]:
        conversation = await self.get_conversation(db, user_id, conversation_id)
        if conversation is None:
            return [], -1
        total = await db.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation_id)
        )
        result = await db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.all()), int(total or 0)

    async def recent_history(
        self, db: AsyncSession, conversation_id: uuid.UUID, token_budget: int
    ) -> list[dict[str, str]]:
        result = await db.stream_scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .execution_options(yield_per=100)
        )
        selected: list[dict[str, str]] = []
        used_tokens = 0
        try:
            async for item in result:
                estimated_tokens = max(1, (len(item.content.encode("utf-8")) + 2) // 3) + 8
                if used_tokens + estimated_tokens > token_budget:
                    break
                selected.append({"role": item.role, "content": item.content})
                used_tokens += estimated_tokens
        finally:
            await result.close()
        return list(reversed(selected))
