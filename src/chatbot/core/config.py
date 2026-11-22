from __future__ import annotations

import os
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Chainlit reads these variables during import; load .env before Chainlit is imported.
load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    app_env: str = "development"
    app_name: str = "Production Chatbot"
    log_level: str = "INFO"
    app_timezone: str = "Asia/Kolkata"
    host: str = "0.0.0.0"
    port: int = 8000
    database_url: str = "postgresql+asyncpg://chatbot:change-me@localhost:5432/chatbot"

    openrouter_api_key: SecretStr | None = None
    openrouter_model: str = "google/gemma-4-31b-it:free"
    openrouter_max_tokens: int = 4096
    openrouter_temperature: float = 0.2
    openrouter_timeout_seconds: int = 90
    openrouter_max_retries: int = 2
    openrouter_app_url: str = "http://localhost:8000"
    openrouter_app_title: str = "Production Chatbot"

    tavily_api_key: SecretStr | None = None
    tavily_max_results: int = 5
    tavily_search_depth: str = "basic"
    tavily_cache_ttl_seconds: int = 300
    search_daily_limit: int = 15
    search_global_daily_limit: int = 200

    oauth_github_client_id: str | None = None
    oauth_github_client_secret: SecretStr | None = None
    chainlit_auth_secret: SecretStr | None = None
    chainlit_url: str = "http://localhost:8000/chat/"

    api_github_client_id: str | None = None
    api_github_client_secret: SecretStr | None = None
    api_github_callback_url: str = "http://localhost:8000/api/v1/auth/github/callback"
    api_auth_success_url: str = "http://localhost:8000/api/docs"
    api_jwt_secret: SecretStr | None = None
    api_jwt_issuer: str = "production-chatbot"
    api_jwt_audience: str = "production-chatbot-api"
    api_access_token_minutes: int = 30
    session_secret: SecretStr | None = None

    github_allowed_users: str = ""
    cors_origins: str = "http://localhost:8000"
    trusted_hosts: str = "localhost,127.0.0.1,testserver"
    secure_cookies: bool = False
    chat_requests_per_minute: int = 10
    search_requests_per_minute: int = 5
    max_history_messages: int = 20
    max_prompt_chars: int = 12000

    @field_validator("app_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown IANA timezone: {value}") from exc
        return value

    @field_validator("tavily_search_depth")
    @classmethod
    def validate_search_depth(cls, value: str) -> str:
        if value not in {"basic", "advanced", "fast", "ultra-fast"}:
            raise ValueError("TAVILY_SEARCH_DEPTH must be basic, advanced, fast, or ultra-fast")
        return value

    @field_validator(
        "openrouter_max_tokens", "openrouter_timeout_seconds", "tavily_max_results",
        "search_daily_limit", "search_global_daily_limit", "tavily_cache_ttl_seconds",
        "api_access_token_minutes",
        "chat_requests_per_minute", "search_requests_per_minute", "max_history_messages",
        "max_prompt_chars",
    )
    @classmethod
    def positive_values(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("This setting must be greater than zero")
        return value

    @field_validator("openrouter_max_retries")
    @classmethod
    def retries_not_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("OPENROUTER_MAX_RETRIES cannot be negative")
        return value

    @model_validator(mode="after")
    def production_guardrails(self) -> "Settings":
        if self.app_env.lower() == "production":
            required = {
                "OPENROUTER_API_KEY": self.openrouter_api_key,
                "TAVILY_API_KEY": self.tavily_api_key,
                "OAUTH_GITHUB_CLIENT_ID": self.oauth_github_client_id,
                "OAUTH_GITHUB_CLIENT_SECRET": self.oauth_github_client_secret,
                "CHAINLIT_AUTH_SECRET": self.chainlit_auth_secret,
                "API_GITHUB_CLIENT_ID": self.api_github_client_id,
                "API_GITHUB_CLIENT_SECRET": self.api_github_client_secret,
                "API_JWT_SECRET": self.api_jwt_secret,
                "SESSION_SECRET": self.session_secret,
            }
            def is_missing(value: SecretStr | str | None) -> bool:
                if value is None:
                    return True
                raw = value.get_secret_value() if isinstance(value, SecretStr) else value
                return not raw.strip() or raw.startswith("replace-with")

            missing = [name for name, value in required.items() if is_missing(value)]
            if missing:
                raise ValueError("Missing production settings: " + ", ".join(missing))
            secrets = [
                self.chainlit_auth_secret,
                self.api_jwt_secret,
                self.session_secret,
            ]
            secret_values = [secret.get_secret_value() for secret in secrets if secret is not None]
            if any(len(value) < 32 for value in secret_values) or len(set(secret_values)) != 3:
                raise ValueError(
                    "Production authentication secrets must be three distinct generated values "
                    "of at least 32 characters each"
                )
            if not self.github_allowed_user_list:
                raise ValueError("GITHUB_ALLOWED_USERS must be configured in production")
            if self.api_access_token_minutes > 60:
                raise ValueError("API_ACCESS_TOKEN_MINUTES cannot exceed 60 in production")
            if not self.secure_cookies:
                raise ValueError("SECURE_COOKIES must be true in production")
            if not self.cors_origin_list or not self.trusted_host_list:
                raise ValueError("CORS_ORIGINS and TRUSTED_HOSTS must be explicitly configured")
            local_hosts = {"localhost", "127.0.0.1", "0.0.0.0", "testserver"}
            if any(host.lower() in local_hosts for host in self.trusted_host_list):
                raise ValueError("Local development hosts are not allowed in production")
            if "*" in self.cors_origin_list or "*" in self.trusted_host_list:
                raise ValueError(
                    "Wildcard CORS origins and trusted hosts are prohibited in production"
                )
            production_urls = {
                "CHAINLIT_URL": self.chainlit_url,
                "API_GITHUB_CALLBACK_URL": self.api_github_callback_url,
                "API_AUTH_SUCCESS_URL": self.api_auth_success_url,
            }
            insecure_urls = [
                name for name, value in production_urls.items()
                if not value.lower().startswith("https://")
            ]
            insecure_origins = [
                origin for origin in self.cors_origin_list
                if not origin.lower().startswith("https://")
            ]
            if insecure_urls or insecure_origins:
                raise ValueError(
                    "Production callback, app, and CORS URLs must use HTTPS: "
                    + ", ".join(insecure_urls + insecure_origins)
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip().rstrip("/") for item in self.cors_origins.split(",") if item.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [item.strip() for item in self.trusted_hosts.split(",") if item.strip()]

    @property
    def github_allowed_user_list(self) -> set[str]:
        return {
            item.strip().lower()
            for item in self.github_allowed_users.split(",")
            if item.strip()
        }

    def secret_value(self, value: SecretStr | None, env_name: str) -> str:
        secret = value.get_secret_value() if value else ""
        if not secret.strip() or secret.startswith("replace-with"):
            raise RuntimeError(f"{env_name} is not configured")
        return secret

    def require_openrouter_key(self) -> str:
        return self.secret_value(self.openrouter_api_key, "OPENROUTER_API_KEY")

    def require_tavily_key(self) -> str:
        return self.secret_value(self.tavily_api_key, "TAVILY_API_KEY")

    def require_api_jwt_secret(self) -> str:
        return self.secret_value(self.api_jwt_secret, "API_JWT_SECRET")

    def require_session_secret(self) -> str:
        return self.secret_value(self.session_secret, "SESSION_SECRET")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    # TavilySearch reads its credential from the process environment.
    if settings.tavily_api_key:
        os.environ.setdefault("TAVILY_API_KEY", settings.tavily_api_key.get_secret_value())
    return settings
