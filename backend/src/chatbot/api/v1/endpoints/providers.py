from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from chatbot.api.dependencies import AppSettings, AuthenticatedUser, get_current_user
from chatbot.schemas.chat import ProviderOption

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("", response_model=list[ProviderOption])
async def list_providers(
    settings: AppSettings,
    _auth: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> list[ProviderOption]:
    return [
        ProviderOption(
            id="openrouter",
            name="OpenRouter",
            model=settings.openrouter_model,
            available=settings.openrouter_configured,
        ),
        ProviderOption(
            id="groq",
            name="Groq",
            model=settings.groq_model,
            available=settings.groq_configured,
        ),
    ]
