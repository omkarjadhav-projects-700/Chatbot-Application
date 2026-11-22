from __future__ import annotations

import secrets
from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse

from chatbot.api.dependencies import AuthenticatedUser

from chatbot.core.config import get_settings
from chatbot.core.logging import get_logger
from chatbot.core.security import create_access_token
from chatbot.services.history_service import HistoryService

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = get_logger(__name__)


@router.get("/github/login", summary="Start GitHub OAuth for the REST API")
async def github_login(request: Request) -> RedirectResponse:
    settings = get_settings()
    if not settings.api_github_client_id or not settings.api_github_client_secret:
        raise HTTPException(status_code=503, detail="REST API GitHub OAuth is not configured")
    state = secrets.token_urlsafe(32)
    request.session["api_github_oauth_state"] = state
    params = {
        "client_id": settings.api_github_client_id,
        "redirect_uri": settings.api_github_callback_url,
        "scope": "read:user user:email",
        "state": state,
    }
    return RedirectResponse(
        f"https://github.com/login/oauth/authorize?{urlencode(params)}", status_code=302
    )


@router.get("/github/callback", summary="Complete GitHub OAuth for the REST API")
async def github_callback(
    request: Request,
    code: Annotated[str, Query(min_length=1, max_length=200)],
    state: Annotated[str, Query(min_length=16, max_length=200)],
) -> RedirectResponse:
    settings = get_settings()
    expected_state = request.session.pop("api_github_oauth_state", None)
    if not expected_state or not secrets.compare_digest(str(expected_state), state):
        raise HTTPException(status_code=400, detail="OAuth state validation failed")
    if not settings.api_github_client_id or not settings.api_github_client_secret:
        raise HTTPException(status_code=503, detail="REST API GitHub OAuth is not configured")

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_response = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.api_github_client_id,
                "client_secret": settings.api_github_client_secret.get_secret_value(),
                "code": code,
                "redirect_uri": settings.api_github_callback_url,
            },
        )
        if token_response.status_code != 200:
            logger.warning("github_oauth_token_exchange_failed", status=token_response.status_code)
            raise HTTPException(status_code=502, detail="GitHub token exchange failed")
        oauth_payload = token_response.json()
        github_token = oauth_payload.get("access_token")
        if not isinstance(github_token, str) or not github_token:
            raise HTTPException(status_code=401, detail="GitHub did not issue an access token")

        user_response = await client.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {github_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if user_response.status_code != 200:
            raise HTTPException(status_code=502, detail="Unable to retrieve GitHub profile")
        github_user = user_response.json()

    github_id = github_user.get("id")
    login = str(github_user.get("login") or "").strip()
    if not isinstance(github_id, int) or github_id <= 0 or not login:
        raise HTTPException(status_code=401, detail="GitHub profile is missing a stable identity")
    allowed = settings.github_allowed_user_list
    if allowed and login.casefold() not in allowed:
        logger.warning("api_github_login_denied", github_login=login)
        raise HTTPException(status_code=403, detail="Your GitHub account is not authorized")

    identifier = f"github:{github_id}"
    await HistoryService().ensure_user(
        identifier,
        {
            "provider": "github",
            "github_id": str(github_id),
            "github_login": login,
            "avatar_url": github_user.get("avatar_url"),
            "name": github_user.get("name"),
        },
    )
    token = create_access_token(subject=identifier, github_login=login, settings=settings)
    csrf_token = secrets.token_urlsafe(32)
    response = RedirectResponse(
        settings.api_auth_success_url, status_code=status.HTTP_303_SEE_OTHER
    )
    response.set_cookie(
        "chatbot_access_token",
        token,
        max_age=settings.api_access_token_minutes * 60,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/api/v1",
    )
    response.set_cookie(
        "csrf_token",
        csrf_token,
        max_age=settings.api_access_token_minutes * 60,
        httponly=False,
        secure=settings.secure_cookies,
        samesite="strict",
        path="/",
    )
    return response


@router.get("/csrf", summary="Return the CSRF token for cookie-authenticated API requests")
async def get_csrf(request: Request) -> dict[str, str]:
    token = request.cookies.get("csrf_token")
    if not token:
        raise HTTPException(status_code=401, detail="Sign in first to obtain a CSRF token")
    return {"csrf_token": token}


@router.post("/logout", summary="Clear the REST API authentication cookies")
async def logout(user: AuthenticatedUser) -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    settings = get_settings()
    response.delete_cookie(
        "chatbot_access_token",
        path="/api/v1",
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        "csrf_token",
        path="/",
        secure=settings.secure_cookies,
        httponly=False,
        samesite="strict",
    )
    return response
