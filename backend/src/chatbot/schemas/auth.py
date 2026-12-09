from pydantic import BaseModel


class UserResponse(BaseModel):
    id: str
    username: str
    display_name: str | None
    avatar_url: str | None


class CsrfResponse(BaseModel):
    csrf_token: str
