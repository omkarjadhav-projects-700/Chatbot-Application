from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Any

import structlog
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from chatbot.api.v1.router import api_router
from chatbot.core.config import Settings, get_settings
from chatbot.db.database import get_engine
from chatbot.web.health import router as health_router

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.add_log_level,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    logger_factory=structlog.PrintLoggerFactory(),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger("chatbot")


def create_app(
    settings: Settings | None = None,
    chat_service: Any | None = None,
    *,
    check_database: bool = True,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_settings = settings or get_settings()
        app.state.settings = active_settings
        if check_database:
            async with get_engine().connect() as connection:
                await connection.execute(text("SELECT 1"))
        if chat_service is None:
            from chatbot.services.chat_service import ChatService

            app.state.chat_service = ChatService(active_settings)
        else:
            app.state.chat_service = chat_service
        yield
        if check_database:
            await get_engine().dispose()

    app = FastAPI(
        title="Evidence Chatbot API",
        version="1.0.0",
        description="Authenticated, source-backed conversational research API.",
        docs_url="/api/docs" if settings and settings.app_env.lower() != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json"
        if settings and settings.app_env.lower() != "production"
        else None,
        lifespan=lifespan,
    )
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: settings

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any):
        started = perf_counter()
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        logger.info(
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed",
                    "fields": [
                        {"path": list(error["loc"]), "message": error["msg"]}
                        for error in exc.errors()
                    ],
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(_: Request, exc: HTTPException) -> JSONResponse:
        code = {
            401: "unauthorized",
            403: "forbidden",
            404: "not_found",
            409: "conflict",
            429: "rate_limited",
            503: "service_unavailable",
        }.get(exc.status_code, "request_error")
        headers = dict(exc.headers or {})
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": code, "message": str(exc.detail)}},
            headers=headers,
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_request_error", error_type=type(exc).__name__, path=request.url.path
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {"code": "internal_error", "message": "An unexpected error occurred"}
            },
        )

    app.include_router(health_router)
    app.include_router(api_router)
    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "chatbot.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
        access_log=False,
    )


if __name__ == "__main__":
    run()
