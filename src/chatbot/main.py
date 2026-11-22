from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from chainlit.utils import mount_chainlit  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import RedirectResponse  # noqa: E402
from starlette.middleware.sessions import SessionMiddleware  # noqa: E402
from starlette.middleware.trustedhost import TrustedHostMiddleware  # noqa: E402

from chatbot.api.v1.router import api_router
from chatbot.core.config import get_settings
from chatbot.core.database import get_engine
from chatbot.core.logging import configure_logging
from chatbot.core.middleware import RequestContextMiddleware
from chatbot.ui import auth as _chainlit_auth  # noqa: F401 - registers OAuth callback
from chatbot.ui import data_layer as _chainlit_data_layer  # noqa: F401 - registers SQL data layer
from chatbot.web.health import router as health_router


def create_app() -> FastAPI:
    settings = get_settings()
    settings.secret_value(settings.chainlit_auth_secret, "CHAINLIT_AUTH_SECRET")
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await get_engine().dispose()
        from chatbot.ui.data_layer import get_data_layer

        data_layer = get_data_layer()
        if data_layer is not None:
            await data_layer.engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description="Authenticated REST API and Chainlit conversational UI.",
        docs_url="/api/docs" if settings.app_env.lower() != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.app_env.lower() != "production" else None,
        lifespan=lifespan,
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.require_session_secret(),
        session_cookie="api_oauth_session",
        same_site="lax",
        https_only=settings.secure_cookies,
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware)
    if settings.trusted_host_list:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_host_list)
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
        )

    app.include_router(health_router)
    app.include_router(api_router)

    @app.get("/", include_in_schema=False)
    async def root_redirect() -> RedirectResponse:
        return RedirectResponse(url="/chat/", status_code=307)

    target = Path(__file__).parent / "ui" / "app.py"
    mount_chainlit(app=app, target=str(target), path="/chat")
    return app
