from fastapi import APIRouter

from chatbot.api.dependencies import AuthenticatedUser

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def get_current_profile(user: AuthenticatedUser) -> dict[str, str]:
    return {"id": user.identifier, "github_login": user.github_login, "provider": "github"}
