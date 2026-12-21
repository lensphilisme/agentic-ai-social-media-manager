from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_validator

from backend.validation import StrictBaseModel, validate_scheduled_time


class DraftGenerateRequest(StrictBaseModel):
    agent_id: int
    topic: str = Field(max_length=2000)
    content_type: str = Field(default="text_post", max_length=50, description="text_post|meme_post|quote_image|carousel_post|reel_script")
    variants: int = Field(default=3, ge=1, le=5)
    max_chars: int | None = Field(default=600, ge=1, le=10000)


class DraftVariantResponse(StrictBaseModel):
    id: int
    variant_index: int
    content: str
    media_url: str | None = None
    media_kind: str | None = None
    created_at: datetime


class DraftResponse(StrictBaseModel):
    id: int
    agent_id: int
    page_id: int
    topic: str = Field(max_length=2000)
    content_type: str
    status: str
    guardrails_report: dict
    created_at: datetime
    variants: list[DraftVariantResponse]


class DraftApproveRequest(StrictBaseModel):
    variant_id: int
    scheduled_time: datetime | None = None
    publish_now: bool = False

    _scheduled = field_validator('scheduled_time')(validate_scheduled_time)

