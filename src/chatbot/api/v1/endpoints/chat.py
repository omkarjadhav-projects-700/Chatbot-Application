from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from chatbot.api.dependencies import AuthenticatedUser
from chatbot.core.exceptions import RateLimitExceeded
from chatbot.core.logging import get_logger
from chatbot.schemas.chat import ChatRequest, ChatResponse
from chatbot.schemas.common import Source
from chatbot.services.chat_service import ChatService
from chatbot.services.history_service import HistoryService

router = APIRouter(prefix="/chat", tags=["chat"])
logger = get_logger(__name__)
_chat_service = ChatService()
_history = HistoryService()


@router.post("", response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def create_chat(request: ChatRequest, user: AuthenticatedUser) -> ChatResponse:
    """Send a message; create a new thread or continue a thread owned by this user."""
    if request.thread_id:
        thread = await _history.get_thread(request.thread_id, user.identifier)
        if thread is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        thread_id = request.thread_id
        previous = await _history.load_recent_messages(thread_id, limit=20)
        history = _history.to_langchain_messages(previous)
    else:
        thread_id = None
        history = []

    async def discard_token(_: str) -> None:
        return None

    try:
        result = await _chat_service.answer(
            question=request.message,
            user_id=user.identifier,
            history=history,
            thinking=request.thinking,
            web_search_enabled=request.web_search,
            on_token=discard_token,
        )
        if thread_id is None:
            thread_id = await _history.create_thread(user.identifier, request.message[:120])
        await _history.append_turn(
            thread_id,
            user.identifier,
            request.message,
            result["answer"],
            result["sources"],
        )
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429, detail=str(exc), headers={"Retry-After": "60"}
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("rest_chat_failed", user_id=user.identifier, thread_id=str(thread_id))
        raise HTTPException(
            status_code=502,
            detail="The chat provider could not complete the request",
        ) from exc

    return ChatResponse(
        thread_id=thread_id,
        answer=result["answer"],
        sources=[Source(**source) for source in result["sources"]],
        search_warning=result.get("search_warning"),
    )
