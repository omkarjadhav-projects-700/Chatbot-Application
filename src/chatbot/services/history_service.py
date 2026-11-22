from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import text

from chatbot.core.database import get_engine


class HistoryService:
    """Share Chainlit conversation storage with the REST API."""

    async def ensure_user(
        self, user_identifier: str, metadata: dict[str, Any] | None = None
    ) -> uuid.UUID:
        async with get_engine().begin() as connection:
            await connection.execute(
                text(
                    '''INSERT INTO users ("id", "identifier", "metadata", "createdAt")
                       VALUES (:id, :identifier, CAST(:metadata AS JSONB), :created_at)
                       ON CONFLICT ("identifier") DO NOTHING'''
                ),
                {
                    "id": uuid.uuid4(),
                    "identifier": user_identifier,
                    "metadata": json.dumps(metadata or {"provider": "github"}),
                    "created_at": datetime.now(UTC).isoformat(),
                },
            )
            result = await connection.execute(
                text('SELECT "id" FROM users WHERE "identifier" = :identifier'),
                {"identifier": user_identifier},
            )
            row = result.mappings().one()
            return uuid.UUID(str(row["id"]))

    async def create_thread(self, user_identifier: str, title: str) -> uuid.UUID:
        user_db_id = await self.ensure_user(user_identifier)
        thread_id = uuid.uuid4()
        created_at = datetime.now(UTC).isoformat()
        async with get_engine().begin() as connection:
            await connection.execute(
                text(
                    '''INSERT INTO threads
                       ("id", "createdAt", "name", "userId", "userIdentifier", "tags", "metadata")
                       VALUES (:id, :created_at, :name, :user_id, :user_identifier, ARRAY[]::TEXT[],
                               CAST(:metadata AS JSONB))'''
                ),
                {
                    "id": thread_id,
                    "created_at": created_at,
                    "name": title[:120],
                    "user_id": user_db_id,
                    "user_identifier": user_identifier,
                    "metadata": json.dumps({"created_by": "chatbot_api"}),
                },
            )
        return thread_id

    async def get_thread(self, thread_id: uuid.UUID, user_identifier: str) -> dict[str, Any] | None:
        async with get_engine().connect() as connection:
            result = await connection.execute(
                text(
                    '''SELECT "id", "name", "createdAt" FROM threads
                       WHERE "id" = :thread_id AND "userIdentifier" = :user_identifier'''
                ),
                {"thread_id": thread_id, "user_identifier": user_identifier},
            )
            row = result.mappings().first()
            if row is None:
                return None
            return {
                "id": uuid.UUID(str(row["id"])),
                "name": row["name"] or "New conversation",
                "created_at": row["createdAt"],
            }

    async def list_threads(
        self, user_identifier: str, limit: int, offset: int
    ) -> list[dict[str, Any]]:
        async with get_engine().connect() as connection:
            result = await connection.execute(
                text(
                    '''SELECT "id", "name", "createdAt" FROM threads
                       WHERE "userIdentifier" = :user_identifier
                       ORDER BY "createdAt" DESC NULLS LAST LIMIT :limit OFFSET :offset'''
                ),
                {"user_identifier": user_identifier, "limit": limit, "offset": offset},
            )
            return [
                {
                    "id": uuid.UUID(str(row["id"])),
                    "name": row["name"] or "New conversation",
                    "created_at": row["createdAt"],
                }
                for row in result.mappings().all()
            ]

    async def load_recent_messages(
        self, thread_id: uuid.UUID, limit: int
    ) -> list[dict[str, Any]]:
        """Return the newest turns in chronological order for model context."""
        async with get_engine().connect() as connection:
            result = await connection.execute(
                text(
                    '''SELECT "id", "type", "output", "createdAt", "metadata"
                       FROM steps WHERE "threadId" = :thread_id
                       AND "type" IN ('user_message', 'assistant_message')
                       ORDER BY "createdAt" DESC NULLS LAST LIMIT :limit'''
                ),
                {"thread_id": thread_id, "limit": limit},
            )
            rows = list(result.mappings().all())
        rows.reverse()
        messages: list[dict[str, Any]] = []
        for row in rows:
            metadata = row["metadata"] or {}
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata)
                except json.JSONDecodeError:
                    metadata = {}
            messages.append(
                {
                    "id": uuid.UUID(str(row["id"])),
                    "role": "user" if row["type"] == "user_message" else "assistant",
                    "content": row["output"] or "",
                    "created_at": row["createdAt"],
                    "sources": metadata.get("sources", []) if isinstance(metadata, dict) else [],
                }
            )
        return messages

    async def list_messages(
        self, thread_id: uuid.UUID, limit: int, offset: int
    ) -> list[dict[str, Any]]:
        async with get_engine().connect() as connection:
            result = await connection.execute(
                text(
                    '''SELECT "id", "type", "output", "createdAt", "metadata"
                       FROM steps WHERE "threadId" = :thread_id
                       AND "type" IN ('user_message', 'assistant_message')
                       ORDER BY "createdAt" ASC NULLS LAST LIMIT :limit OFFSET :offset'''
                ),
                {"thread_id": thread_id, "limit": limit, "offset": offset},
            )
            messages: list[dict[str, Any]] = []
            for row in result.mappings().all():
                metadata = row["metadata"] or {}
                if isinstance(metadata, str):
                    try:
                        metadata = json.loads(metadata)
                    except json.JSONDecodeError:
                        metadata = {}
                messages.append(
                    {
                        "id": uuid.UUID(str(row["id"])),
                        "role": "user" if row["type"] == "user_message" else "assistant",
                        "content": row["output"] or "",
                        "created_at": row["createdAt"],
                        "sources": (
                            metadata.get("sources", []) if isinstance(metadata, dict) else []
                        ),
                    }
                )
            return messages

    async def append_turn(
        self,
        thread_id: uuid.UUID,
        user_identifier: str,
        question: str,
        answer: str,
        sources: list[dict[str, Any]],
    ) -> None:
        if await self.get_thread(thread_id, user_identifier) is None:
            raise LookupError("Thread not found")
        created = datetime.now(UTC)
        steps = [
            {
                "id": uuid.uuid4(), "name": "User", "type": "user_message",
                "output": question, "metadata": json.dumps({}),
                "created_at": created.isoformat(),
            },
            {
                "id": uuid.uuid4(), "name": "Assistant", "type": "assistant_message",
                "output": answer, "metadata": json.dumps({"sources": sources}),
                "created_at": (created + timedelta(milliseconds=1)).isoformat(),
            },
        ]
        async with get_engine().begin() as connection:
            for step in steps:
                await connection.execute(
                    text(
                        '''INSERT INTO steps
                           ("id", "name", "type", "threadId", "streaming", "isError",
                            "metadata", "output", "createdAt")
                           VALUES (:id, :name, :type, :thread_id, FALSE, FALSE,
                                   CAST(:metadata AS JSONB), :output, :created_at)'''
                    ),
                    {**step, "thread_id": thread_id},
                )
            await connection.execute(
                text("""UPDATE threads SET "name" = COALESCE(NULLIF("name", ''), :name)
                       WHERE "id" = :id"""),
                {"name": question[:120], "id": thread_id},
            )

    async def delete_thread(self, thread_id: uuid.UUID, user_identifier: str) -> bool:
        async with get_engine().begin() as connection:
            result = await connection.execute(
                text(
                    'DELETE FROM threads WHERE "id" = :id '
                    'AND "userIdentifier" = :user_identifier'
                ),
                {"id": thread_id, "user_identifier": user_identifier},
            )
            return result.rowcount > 0

    @staticmethod
    def to_langchain_messages(messages: list[dict[str, Any]]) -> list[BaseMessage]:
        mapped: list[BaseMessage] = []
        for item in messages:
            content = item.get("content")
            if not isinstance(content, str) or not content.strip():
                continue
            if item.get("role") == "user":
                mapped.append(HumanMessage(content=content))
            elif item.get("role") == "assistant":
                mapped.append(AIMessage(content=content))
        return mapped

    @staticmethod
    def from_chainlit_steps(
        steps: list[dict[str, Any]], max_messages: int = 20
    ) -> list[BaseMessage]:
        messages: list[BaseMessage] = []
        ordered = sorted(
            steps,
            key=lambda item: str(item.get("createdAt") or item.get("start") or ""),
        )
        for step in ordered:
            step_type = step.get("type")
            content = step.get("output")
            if not isinstance(content, str) or not content.strip() or step.get("isError"):
                continue
            if step_type == "user_message":
                messages.append(HumanMessage(content=content))
            elif step_type == "assistant_message":
                messages.append(AIMessage(content=content))
        return messages[-max_messages:]

    @staticmethod
    def without_last_exchange(messages: list[BaseMessage], question: str) -> list[BaseMessage]:
        if len(messages) >= 2:
            previous_question, previous_answer = messages[-2:]
            if (
                isinstance(previous_question, HumanMessage)
                and isinstance(previous_answer, AIMessage)
                and isinstance(previous_question.content, str)
                and previous_question.content.strip() == question.strip()
            ):
                return messages[:-2]
        return messages
