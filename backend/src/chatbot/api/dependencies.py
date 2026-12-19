from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from chatbot.core.config import Settings, get_settings
from chatbot.core.security import hash_token, verify_csrf_token
from chatbot.db.database import get_db
from chatbot.db.models import Session, User

Database = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@dataclass(frozen=True)
class AuthenticatedUser:
    user: User
    session_token: str


async def get_current_user(request: Request, db: Database) -> AuthenticatedUser:
    token = request.cookies.get("chatbot_session")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign-in required")
    result = await db.execute(
        select(Session, User)
        .join(User, User.id == Session.user_id)
        .where(Session.token_hash == hash_token(token), Session.expires_at > datetime.now(UTC))
    )
    row = result.first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign-in required")
    session, user = row
    return AuthenticatedUser(user=user, session_token=token)


async def require_csrf(
    request: Request,
    auth: Annotated[AuthenticatedUser, Depends(get_current_user)],
    settings: AppSettings,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> AuthenticatedUser:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != settings.frontend_origin.rstrip("/"):
        raise HTTPException(status_code=403, detail="Request origin is not allowed")
    if not csrf_header or not verify_csrf_token(
        auth.session_token,
        settings.require_secret(settings.session_secret, "SESSION_SECRET"),
        csrf_header,
    ):
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    return auth


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
