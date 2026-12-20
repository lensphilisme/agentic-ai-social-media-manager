from __future__ import annotations

from pydantic import Field
from backend.validation import StrictBaseModel


class ImageGenerateRequest(StrictBaseModel):
    prompt: str
    size: str = Field(default="1024x1024", description="OpenAI size string like 1024x1024")


class ImageGenerateResponse(StrictBaseModel):
    provider: str
    model: str
    prompt: str
    b64_png: str | None = None
    url: str | None = None

