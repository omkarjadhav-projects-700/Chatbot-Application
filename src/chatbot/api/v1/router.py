from fastapi import APIRouter

from chatbot.api.v1.auth import router as auth_router
from chatbot.api.v1.endpoints.chat import router as chat_router
from chatbot.api.v1.endpoints.search import router as search_router
from chatbot.api.v1.endpoints.threads import router as threads_router
from chatbot.api.v1.endpoints.users import router as users_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(chat_router)
api_router.include_router(threads_router)
api_router.include_router(search_router)
api_router.include_router(users_router)
