class RateLimitExceeded(Exception):
    def __init__(self, message: str, retry_after: int = 60) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class SearchUnavailable(Exception):
    pass


class GuardrailBlocked(Exception):
    pass


class AnswerUnavailable(Exception):
    pass
