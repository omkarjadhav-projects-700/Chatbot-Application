from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query, Response, status

from chatbot.api.dependencies import AuthenticatedUser
from chatbot.schemas.thread import (
    ThreadDetail,
    ThreadListResponse,
    ThreadMessage,
    ThreadMessagesResponse,
    ThreadSummary,
)
from chatbot.services.history_service import HistoryService

router = APIRouter(prefix="/threads", tags=["threads"])
_history = HistoryService()


@router.get("", response_model=ThreadListResponse)
async def list_threads(
    user: AuthenticatedUser,
    limit: int = Query(default=20, ge=1, le=100, description="Maximum number of threads"),
    offset: int = Query(default=0, ge=0, le=100000, description="Number of threads to skip"),
) -> ThreadListResponse:
    items = await _history.list_threads(user.identifier, limit, offset)
    return ThreadListResponse(
        items=[ThreadSummary(**item) for item in items], limit=limit, offset=offset
    )


@router.get("/{thread_id}", response_model=ThreadDetail)
async def get_thread(
    thread_id: Annotated[UUID, Path(description="Conversation UUID")],
    user: AuthenticatedUser,
) -> ThreadDetail:
    item = await _history.get_thread(thread_id, user.identifier)
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ThreadDetail(**item)


@router.get("/{thread_id}/messages", response_model=ThreadMessagesResponse)
async def get_thread_messages(
    thread_id: Annotated[UUID, Path(description="Conversation UUID")],
    user: AuthenticatedUser,
    limit: int = Query(default=50, ge=1, le=200, description="Maximum number of messages"),
    offset: int = Query(default=0, ge=0, le=100000, description="Number of messages to skip"),
) -> ThreadMessagesResponse:
    thread = await _history.get_thread(thread_id, user.identifier)
    if thread is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    items = await _history.list_messages(thread_id, limit, offset)
    return ThreadMessagesResponse(
        thread_id=thread_id,
        items=[ThreadMessage(**item) for item in items],
        limit=limit,
        offset=offset,
    )


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread(
    thread_id: Annotated[UUID, Path(description="Conversation UUID")],
    user: AuthenticatedUser,
) -> Response:
    deleted = await _history.delete_thread(thread_id, user.identifier)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
