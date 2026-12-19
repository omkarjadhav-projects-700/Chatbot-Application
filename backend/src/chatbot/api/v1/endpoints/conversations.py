from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from chatbot.api.dependencies import (
    AppSettings,
    AuthenticatedUser,
    Database,
    client_ip,
    get_current_user,
    require_csrf,
)
from chatbot.core.exceptions import (
    AnswerUnavailable,
    GuardrailBlocked,
    RateLimitExceeded,
    SearchUnavailable,
)
from chatbot.core.rate_limit import consume_bucket
from chatbot.db.models import Conversation, Message
from chatbot.schemas.chat import (
    ChatResponse,
    ConversationCreate,
    ConversationDetail,
    ConversationList,
    ConversationSummary,
    MessageCreate,
    MessageList,
)
from chatbot.schemas.common import MessageResponse
from chatbot.services.chat_service import ChatService
from chatbot.services.history_service import HistoryService

router = APIRouter(prefix="/conversations", tags=["conversations"])
history_service = HistoryService()


def _chat_service(request: Request) -> ChatService:
    service = getattr(request.app.state, "chat_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Chat service is not ready")
    return service


@router.get("", response_model=ConversationList)
async def list_conversations(
    auth: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Database,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
) -> ConversationList:
    items, total = await history_service.list_conversations(db, auth.user.id, limit, offset)
    return ConversationList(
        items=[ConversationSummary.model_validate(item) for item in items],
        limit=limit,
        offset=offset,
        total=total,
    )


@router.post("", response_model=ConversationDetail, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    auth: Annotated[AuthenticatedUser, Depends(require_csrf)],
    db: Database,
) -> ConversationDetail:
    conversation = Conversation(
        user_id=auth.user.id,
        title=payload.title.strip() if payload.title else "New conversation",
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return ConversationDetail.model_validate(conversation)


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: uuid.UUID,
    auth: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Database,
) -> ConversationDetail:
    conversation = await history_service.get_conversation(db, auth.user.id, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationDetail.model_validate(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    auth: Annotated[AuthenticatedUser, Depends(require_csrf)],
    db: Database,
) -> Response:
    conversation = await history_service.get_conversation(db, auth.user.id, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await db.delete(conversation)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/messages", response_model=MessageList)
async def list_messages(
    conversation_id: uuid.UUID,
    auth: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Database,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
) -> MessageList:
    items, total = await history_service.list_messages(
        db, auth.user.id, conversation_id, limit, offset
    )
    if total < 0:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return MessageList(
        conversation_id=conversation_id,
        items=[MessageResponse.model_validate(item) for item in items],
        limit=limit,
        offset=offset,
        total=total,
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=ChatResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    request: Request,
    auth: Annotated[AuthenticatedUser, Depends(require_csrf)],
    db: Database,
    settings: AppSettings,
) -> ChatResponse:
    if len(payload.content) > settings.max_message_chars:
        raise HTTPException(status_code=422, detail="Message exceeds the configured size limit")
    conversation = await history_service.get_conversation(db, auth.user.id, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    try:
        await consume_bucket(
            db,
            scope="chat-user-minute",
            subject=auth.user.id,
            limit=settings.requests_per_user_minute,
            privacy_key=settings.require_secret(settings.session_secret, "SESSION_SECRET"),
        )
        await consume_bucket(
            db,
            scope="chat-ip-minute",
            subject=client_ip(request),
            limit=settings.requests_per_ip_minute,
            privacy_key=settings.require_secret(settings.session_secret, "SESSION_SECRET"),
        )
        await db.commit()
        recent = await history_service.recent_history(
            db, conversation_id, settings.model_context_tokens
        )
        result = await _chat_service(request).answer(
            question=payload.content,
            user_id=auth.user.id,
            history=recent,
            db=db,
            provider=payload.provider,
        )
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except SearchUnavailable as exc:
        raise HTTPException(
            status_code=503, detail=str(exc), headers={"Retry-After": "30"}
        ) from exc
    except GuardrailBlocked as exc:
        raise HTTPException(
            status_code=503,
            detail="Safety checks could not approve a response. Please retry later.",
        ) from exc
    except AnswerUnavailable as exc:
        raise HTTPException(
            status_code=503, detail=str(exc), headers={"Retry-After": "10"}
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    now = datetime.now(UTC)
    user_message = Message(
        conversation_id=conversation_id,
        role="user",
        content=payload.content,
        sources=[],
        created_at=now,
    )
    assistant_message = Message(
        conversation_id=conversation_id,
        role="assistant",
        content=result["answer"],
        sources=result["sources"],
        created_at=now + timedelta(milliseconds=1),
    )
    if conversation.title == "New conversation":
        conversation.title = payload.content[:80]
    conversation.updated_at = now
    db.add_all([user_message, assistant_message])
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(assistant_message)
    return ChatResponse(
        user_message=MessageResponse.model_validate(user_message),
        assistant_message=MessageResponse.model_validate(assistant_message),
        search_warning=result.get("search_warning"),
    )
