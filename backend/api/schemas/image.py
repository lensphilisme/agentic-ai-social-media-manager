from __future__ import annotations

from pydantic import Field
from backend.validation import StrictBaseModel


class ImageGenerateRequest(StrictBaseModel):
    prompt: str = Field(max_length=10000)
    size: str = Field(default="1024x1024", max_length=32, description="OpenAI size string like 1024x1024")


class ImageGenerateResponse(StrictBaseModel):
    provider: str
    model: str
    prompt: str = Field(max_length=10000)
    b64_png: str | None = None
    url: str | None = None

