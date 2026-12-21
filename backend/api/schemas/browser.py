from __future__ import annotations

from pydantic import Field
from backend.validation import StrictBaseModel


class BrowserCaptureRequest(StrictBaseModel):
    agent_id: int = Field(..., description="Agent requesting the capture (used for storage scoping)")
    url: str = Field(max_length=2048)
    full_page: bool = True
    wait_ms: int = Field(default=1200, ge=0, le=5000)
    viewport_width: int = Field(default=1280, ge=320, le=2560)
    viewport_height: int = Field(default=720, ge=240, le=2560)


class BrowserCaptureResponse(StrictBaseModel):
    agent_id: int
    url: str
    media_url: str
    rel_path: str

