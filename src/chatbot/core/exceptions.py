class AppError(Exception):
    """Base application exception safe to map to API/UI responses."""


class SearchQuotaExceeded(AppError):
    """The user's daily web-search allowance has been exhausted."""


class SearchUnavailable(AppError):
    """Tavily is not configured or cannot complete a search."""


class RateLimitExceeded(AppError):
    """The user has exceeded an application request rate limit."""


class LLMUnavailable(AppError):
    """The model provider could not complete a request."""
