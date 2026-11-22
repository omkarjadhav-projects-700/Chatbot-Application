from __future__ import annotations

import chainlit as cl

from chatbot.core.config import get_settings
from chatbot.core.logging import get_logger

logger = get_logger(__name__)


@cl.oauth_callback
async def oauth_callback(
    provider_id: str,
    token: str,
    raw_user_data: dict,
    default_app_user: cl.User,
    id_token: str | None = None,
) -> cl.User | None:
    """Chainlit GitHub OAuth; use the immutable GitHub numeric ID as app identity."""
    if provider_id != "github":
        return None
    settings = get_settings()
    github_id = raw_user_data.get("id")
    login = str(raw_user_data.get("login") or "").strip()
    if not isinstance(github_id, (int, str)) or not str(github_id).isdigit() or not login:
        logger.warning("chainlit_oauth_invalid_profile")
        return None
    allowed = settings.github_allowed_user_list
    if allowed and login.casefold() not in allowed:
        logger.warning("chainlit_github_login_denied", github_login=login)
        return None
    return cl.User(
        identifier=f"github:{github_id}",
        metadata={
            "provider": "github",
            "github_id": str(github_id),
            "github_login": login,
            "name": raw_user_data.get("name"),
            "email": raw_user_data.get("email"),
            "avatar_url": raw_user_data.get("avatar_url"),
        },
    )
