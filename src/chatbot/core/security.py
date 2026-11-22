from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import InvalidTokenError

from chatbot.core.config import Settings


class TokenValidationError(Exception):
    """Raised when an API access token is invalid, expired, or mis-scoped."""


def create_access_token(
    *, subject: str, github_login: str, settings: Settings, now: datetime | None = None
) -> str:
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(minutes=settings.api_access_token_minutes)
    payload: dict[str, Any] = {
        "sub": subject,
        "github_login": github_login,
        "iss": settings.api_jwt_issuer,
        "aud": settings.api_jwt_audience,
        "iat": issued_at,
        "nbf": issued_at,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.require_api_jwt_secret(), algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.require_api_jwt_secret(),
            algorithms=["HS256"],
            issuer=settings.api_jwt_issuer,
            audience=settings.api_jwt_audience,
            options={"require": ["sub", "exp", "iat", "iss", "aud"]},
            leeway=5,
        )
    except InvalidTokenError as exc:
        raise TokenValidationError("Invalid or expired access token") from exc
    subject = payload.get("sub")
    if (
        not isinstance(subject, str)
        or not subject.startswith("github:")
        or not subject.removeprefix("github:").isdigit()
    ):
        raise TokenValidationError("Invalid token subject")
    return payload
