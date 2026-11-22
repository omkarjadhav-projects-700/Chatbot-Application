from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorResponse(APIModel):
    error: str
    message: str
    request_id: str | None = None


class Source(APIModel):
    title: str = Field(max_length=300)
    url: str = Field(max_length=2000)
    snippet: str = Field(default="", max_length=2000)
    published_date: str | None = Field(default=None, max_length=80)
