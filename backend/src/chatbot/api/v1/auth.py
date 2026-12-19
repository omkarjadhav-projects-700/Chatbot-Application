from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import delete

from chatbot.api.dependencies import (
    AppSettings,
    AuthenticatedUser,
    Database,
    client_ip,
    get_current_user,
    require_csrf,
)
from chatbot.core.exceptions import RateLimitExceeded
from chatbot.core.rate_limit import consume_bucket
from chatbot.core.security import (
    create_csrf_token,
    create_pkce_pair,
    create_session_token,
    hash_token,
    verify_oauth_state,
)
from chatbot.db.models import OAuthTransaction, Session, User
from chatbot.schemas.auth import CsrfResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/github/login", summary="Start GitHub OAuth")
async def github_login(
    request: Request,
    db: Database,
    settings: AppSettings,
) -> RedirectResponse:
    try:
        await consume_bucket(
            db,
            scope="oauth-ip-minute",
            subject=client_ip(request),
            limit=10,
            privacy_key=settings.require_secret(settings.session_secret, "SESSION_SECRET"),
        )
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    state = secrets.token_urlsafe(32)
    verifier, challenge = create_pkce_pair()
    db.add(
        OAuthTransaction(
            state_hash=hash_token(state),
            code_verifier=verifier,
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.oauth_state_ttl_seconds),
        )
    )
    await db.execute(
        delete(OAuthTransaction).where(OAuthTransaction.expires_at <= datetime.now(UTC))
    )
    await db.commit()
    params = {
        "client_id": settings.github_client_id,
        "redirect_uri": settings.github_callback_url,
        "scope": "read:user",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "allow_signup": "true",
    }
    response = RedirectResponse(
        f"https://github.com/login/oauth/authorize?{urlencode(params)}", status_code=302
    )
    response.set_cookie(
        "oauth_state",
        state,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=settings.oauth_state_ttl_seconds,
        path="/api/v1/auth/github/callback",
    )
    return response


@router.get("/github/callback", summary="Finish GitHub OAuth")
async def github_callback(
    request: Request,
    db: Database,
    code: Annotated[str, Query(min_length=1, max_length=200)],
    state: Annotated[str, Query(min_length=20, max_length=200)],
    settings: AppSettings,
) -> Response:
    browser_state = request.cookies.get("oauth_state")
    if not browser_state or not verify_oauth_state(browser_state, state):
        raise HTTPException(status_code=400, detail="OAuth state validation failed")

    transaction = await db.execute(
        delete(OAuthTransaction)
        .where(
            OAuthTransaction.state_hash == hash_token(state),
            OAuthTransaction.expires_at > datetime.now(UTC),
        )
        .returning(OAuthTransaction.code_verifier)
    )
    verifier = transaction.scalar_one_or_none()
    await db.commit()
    if verifier is None:
        raise HTTPException(status_code=400, detail="OAuth state validation failed")

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            token_response = await client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": settings.github_client_id,
                    "client_secret": settings.require_secret(
                        settings.github_client_secret, "GITHUB_CLIENT_SECRET"
                    ),
                    "code": code,
                    "redirect_uri": settings.github_callback_url,
                    "code_verifier": verifier,
                },
            )
            token_response.raise_for_status()
            payload = token_response.json()
            access_token = payload.get("access_token")
            if not isinstance(access_token, str) or not access_token:
                raise ValueError("OAuth token exchange returned no access token")
            profile_response = await client.get(
                "https://api.github.com/user",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            profile_response.raise_for_status()
            profile = profile_response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=502, detail="GitHub sign-in could not be completed"
        ) from exc

    github_id = profile.get("id") if isinstance(profile, dict) else None
    username = profile.get("login") if isinstance(profile, dict) else None
    if isinstance(github_id, bool) or not isinstance(github_id, int) or github_id <= 0:
        raise HTTPException(status_code=502, detail="GitHub profile did not include a valid ID")
    if not isinstance(username, str) or not username.strip():
        raise HTTPException(status_code=502, detail="GitHub profile did not include a username")

    user_id = str(github_id)
    user = await db.get(User, user_id)
    if user is None:
        user = User(
            id=user_id,
            username=username.strip(),
            display_name=profile.get("name"),
            avatar_url=profile.get("avatar_url"),
        )
        db.add(user)
    else:
        user.username = username.strip()
        user.display_name = profile.get("name")
        user.avatar_url = profile.get("avatar_url")

    session_token = create_session_token()
    await db.execute(delete(Session).where(Session.expires_at <= datetime.now(UTC)))
    db.add(
        Session(
            token_hash=hash_token(session_token),
            user_id=user_id,
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.session_ttl_seconds),
        )
    )
    await db.commit()

    response = RedirectResponse(
        settings.frontend_origin.rstrip("/"), status_code=status.HTTP_303_SEE_OTHER
    )
    response.set_cookie(
        "chatbot_session",
        session_token,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=settings.session_ttl_seconds,
        path="/",
    )
    response.delete_cookie(
        "oauth_state",
        path="/api/v1/auth/github/callback",
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/me", response_model=UserResponse)
async def get_me(auth: Annotated[AuthenticatedUser, Depends(get_current_user)]) -> UserResponse:
    return UserResponse(
        id=auth.user.id,
        username=auth.user.username,
        display_name=auth.user.display_name,
        avatar_url=auth.user.avatar_url,
    )


@router.get("/csrf", response_model=CsrfResponse)
async def get_csrf(
    auth: Annotated[AuthenticatedUser, Depends(get_current_user)],
    settings: AppSettings,
) -> CsrfResponse:
    token = create_csrf_token(
        auth.session_token, settings.require_secret(settings.session_secret, "SESSION_SECRET")
    )
    return CsrfResponse(csrf_token=token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    auth: Annotated[AuthenticatedUser, Depends(require_csrf)],
    db: Database,
    settings: AppSettings,
) -> Response:
    session = await db.get(Session, hash_token(auth.session_token))
    if session is not None:
        await db.delete(session)
    await db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        "chatbot_session",
        path="/",
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )
    return response
