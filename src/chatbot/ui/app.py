from __future__ import annotations

from urllib.parse import quote

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage

load_dotenv()

import chainlit as cl  # noqa: E402
from chainlit.input_widget import Switch  # noqa: E402

from chatbot.core.exceptions import RateLimitExceeded
from chatbot.core.logging import get_logger
from chatbot.services.access_service import AccessService
from chatbot.services.chat_service import ChatService
from chatbot.services.history_service import HistoryService
from chatbot.ui import auth as _auth  # noqa: F401
from chatbot.ui import data_layer as _data_layer  # noqa: F401

logger = get_logger(__name__)
_chat_service = ChatService()


async def _send_chat_settings() -> None:
    settings = await cl.ChatSettings(
        [
            Switch(
                id="thinking",
                label="Thinking mode",
                initial=False,
                description="Use a larger reasoning budget. Private reasoning is never displayed.",
            ),
            Switch(
                id="web_search",
                label="Web search",
                initial=True,
                description="Search Tavily for source-backed factual answers.",
            ),
        ]
    ).send()
    cl.user_session.set("chat_settings", settings or {})


@cl.on_chat_start
async def on_chat_start() -> None:
    cl.user_session.set("conversation_history", [])
    await _send_chat_settings()
    await cl.Message(
        content=(
            "Welcome. I can answer questions and use Tavily to retrieve public sources. "
            "Use the sidebar to configure Thinking mode and Web search."
        )
    ).send()


@cl.on_chat_resume
async def on_chat_resume(thread: dict) -> None:
    steps = thread.get("steps", [])
    history = HistoryService.from_chainlit_steps(steps if isinstance(steps, list) else [])
    cl.user_session.set("conversation_history", history)
    await _send_chat_settings()
    logger.info("chainlit_thread_resumed", thread_id=thread.get("id"), history_count=len(history))


@cl.on_settings_update
async def on_settings_update(settings: dict) -> None:
    cl.user_session.set("chat_settings", settings)


async def _respond(question: str, *, is_retry: bool = False) -> None:
    if not question.strip():
        await cl.ErrorMessage(content="Please enter a message.").send()
        return
    if len(question) > _chat_service.settings.max_prompt_chars:
        await cl.ErrorMessage(content="Your message exceeds the configured size limit.").send()
        return
    try:
        user_id = AccessService.current_user_id()
    except PermissionError as exc:
        await cl.ErrorMessage(content=str(exc)).send()
        return

    settings = cl.user_session.get("chat_settings", {}) or {}
    thinking = bool(settings.get("thinking", False))
    web_search_enabled = bool(settings.get("web_search", True))
    history = list(cl.user_session.get("conversation_history", []))
    if is_retry:
        history = HistoryService.without_last_exchange(history, question)

    retry = cl.Action(
        name="retry_last_answer", label="Retry answer", icon="refresh-cw",
        tooltip="Regenerate the previous answer", payload={"question": question},
    )
    outgoing = cl.Message(content="", actions=[retry])
    await outgoing.send()

    try:
        async with cl.Step(name="Research and answer", type="run") as step:
            step.input = question

            async def stream_token(token: str) -> None:
                await outgoing.stream_token(token)

            result = await _chat_service.answer(
                question=question,
                user_id=user_id,
                history=history,
                thinking=thinking,
                web_search_enabled=web_search_enabled,
                on_token=stream_token,
            )
            step.output = f"Answer generated; {len(result['sources'])} source(s) attached."

        history.extend([HumanMessage(content=question), AIMessage(content=result["answer"])])
        cl.user_session.set("conversation_history", history[-20:])

        footer: list[str] = []
        if result.get("search_warning"):
            footer.append(f"\n\n> **Search note:** {result['search_warning']}")
        if result.get("sources"):
            footer.append("\n\n### Sources")
            for index, source in enumerate(result["sources"], start=1):
                title = source["title"].replace("\r", " ").replace("\n", " ")
                title = title.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
                safe_url = quote(source["url"], safe=":/?&=#%+;,@-._~")
                published = source.get("published_date")
                date_label = f" — published {published}" if published else ""
                footer.append(f"{index}. [{title}](<{safe_url}>){date_label}")
        if footer:
            await outgoing.stream_token("\n".join(footer))
        await outgoing.update()
    except RateLimitExceeded as exc:
        await cl.ErrorMessage(content=str(exc)).send()
    except Exception:
        logger.exception("chainlit_chat_failed", user_id=user_id)
        await cl.ErrorMessage(
            content=(
                "The response could not be completed. Check server logs/provider status and retry."
            )
        ).send()


@cl.on_message
async def on_message(message: cl.Message) -> None:
    await _respond(message.content)


@cl.action_callback("retry_last_answer")
async def retry_last_answer(action: cl.Action) -> None:
    payload = action.payload or {}
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        await cl.ErrorMessage(content="The previous question is unavailable for retry.").send()
        return
    await action.remove()
    await _respond(question, is_retry=True)
