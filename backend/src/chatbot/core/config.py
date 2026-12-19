from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    database_url: str
    session_secret: SecretStr
    github_client_id: str
    github_client_secret: SecretStr
    github_callback_url: str
    openrouter_api_key: SecretStr
    openrouter_model: str
    groq_api_key: SecretStr | None = None
    groq_model: str = ""
    tavily_api_key: SecretStr
    frontend_origin: str = "http://localhost:5173"
    secure_cookies: bool = False
    max_message_chars: int = 12000
    model_context_tokens: int = 32768
    model_output_tokens: int = 4096
    requests_per_user_minute: int = 12
    requests_per_ip_minute: int = 30
    searches_per_user_day: int = 30
    searches_global_day: int = 1000
    tavily_max_results: int = 5
    oauth_state_ttl_seconds: int = 600
    session_ttl_seconds: int = 604800

    @field_validator(
        "max_message_chars",
        "model_context_tokens",
        "model_output_tokens",
        "requests_per_user_minute",
        "requests_per_ip_minute",
        "searches_per_user_day",
        "searches_global_day",
        "tavily_max_results",
        "oauth_state_ttl_seconds",
        "session_ttl_seconds",
    )
    @classmethod
    def positive_setting(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("setting must be greater than zero")
        return value

    @field_validator("session_secret")
    @classmethod
    def strong_session_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("SESSION_SECRET must contain at least 32 characters")
        return value

    @model_validator(mode="after")
    def production_requirements(self) -> Settings:
        if self.model_context_tokens <= self.model_output_tokens + 512:
            raise ValueError("MODEL_CONTEXT_TOKENS must exceed MODEL_OUTPUT_TOKENS by at least 513")
        if self.app_env.lower() == "production":
            required = {
                "GITHUB_CLIENT_ID": self.github_client_id,
                "GITHUB_CLIENT_SECRET": self.github_client_secret.get_secret_value(),
                "SESSION_SECRET": self.session_secret.get_secret_value(),
                "OPENROUTER_API_KEY": self.openrouter_api_key.get_secret_value(),
                "OPENROUTER_MODEL": self.openrouter_model,
                "TAVILY_API_KEY": self.tavily_api_key.get_secret_value(),
                "DATABASE_URL": self.database_url,
                "GITHUB_CALLBACK_URL": self.github_callback_url,
                "FRONTEND_ORIGIN": self.frontend_origin,
            }
            placeholders = ("REPLACE_WITH", "YOUR_DOMAIN", "YOUR_EMAIL", "GENERATE_")
            missing = [
                name
                for name, value in required.items()
                if not value.strip()
                or any(marker in value.upper() for marker in placeholders)
            ]
            if missing:
                raise ValueError("Configure production values for: " + ", ".join(missing))
            if not self.secure_cookies:
                raise ValueError("SECURE_COOKIES must be true in production")
            if not self.github_callback_url.startswith("https://"):
                raise ValueError("GITHUB_CALLBACK_URL must use HTTPS in production")
            if not self.frontend_origin.startswith("https://"):
                raise ValueError("FRONTEND_ORIGIN must use HTTPS in production")
            if "localhost" in self.database_url or "change-me" in self.database_url:
                raise ValueError("DATABASE_URL must point to a configured production database")
        if not self.database_url.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg driver")
        return self

    def require_secret(self, value: SecretStr, name: str) -> str:
        secret = value.get_secret_value().strip()
        if not secret or any(
            marker in secret.upper()
            for marker in ("REPLACE_WITH", "YOUR_", "GENERATE_")
        ):
            raise RuntimeError(f"{name} is not configured")
        return secret

    @property
    def groq_configured(self) -> bool:
        if self.groq_api_key is None or not self.groq_model.strip():
            return False
        secret = self.groq_api_key.get_secret_value().strip()
        return bool(secret) and not any(
            marker in secret.upper() for marker in ("REPLACE_WITH", "YOUR_", "GENERATE_")
        )

    @property
    def openrouter_configured(self) -> bool:
        secret = self.openrouter_api_key.get_secret_value().strip()
        return bool(secret) and not any(
            marker in secret.upper() for marker in ("REPLACE_WITH", "YOUR_", "GENERATE_")
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
