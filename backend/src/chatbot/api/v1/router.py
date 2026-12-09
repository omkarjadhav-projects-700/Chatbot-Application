from fastapi import APIRouter

from chatbot.api.v1.auth import router as auth_router
from chatbot.api.v1.endpoints.conversations import router as conversations_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(conversations_router)
