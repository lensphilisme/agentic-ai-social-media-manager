from __future__ import annotations

from backend.content_engine.models import ContentResponse, ContentType, Platform, ViralPostSpec
from backend.validation import StrictBaseModel


class ContentGenerateRequest(StrictBaseModel):
    agent_id: int
    platform: Platform = "facebook"
    content_type: ContentType = "text_post"
    spec: ViralPostSpec
    max_chars: int | None = 600


class ContentGenerateResponse(ContentResponse):
    pass

