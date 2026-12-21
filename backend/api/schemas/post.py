from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import Field, field_validator, field_serializer

from backend.validation import (
    StrictBaseModel, as_utc, optional_media_url, validate_media_url,
    validate_scheduled_time,
)


class PostCreateRequest(StrictBaseModel):
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)
    agent_id: int
    page_id: int
    content: str = Field(max_length=63206)
    media_url: str | None = None
    media_urls: list[str] = Field(default_factory=list, max_length=10)
    content_type: str | None = Field(default=None, max_length=50)
    scheduled_time: datetime | None = None
    publish_now: bool = Field(default=False, description="If true, enqueue immediate publish via workers")
    approved: bool = Field(default=False, description="If true, this post is approved for publishing when due")

    _scheduled = field_validator('scheduled_time')(validate_scheduled_time)
    _media_url = field_validator('media_url')(optional_media_url)
    _media_urls = field_validator('media_urls')(
        lambda urls: [validate_media_url(u) for u in urls] if urls else urls)


class PostResponse(StrictBaseModel):
    revision: int = 1
    id: int
    agent_id: int
    page_id: int
    content: str
    media_url: str | None = None
    media_urls: list[str] = Field(default_factory=list)
    content_json: dict | None = None
    story_share: bool | None = None
    content_type: str
    post_status: str
    error_message: str | None = None
    platform_post_id: str | None = None
    instagram_media_id: str | None = None
    instagram_status: str | None = None
    instagram_caption_truncated: bool = False
    approved: bool = False
    approved_at: datetime | None = None
    # Wave 4 evergreen recycling state (default off).
    evergreen: bool = False
    evergreen_cooldown_days: int = 30
    evergreen_max_recycles: int = 6
    evergreen_recycle_count: int = 0
    evergreen_last_recycled_at: datetime | None = None
    evergreen_vary_caption: bool = False
    evergreen_source_id: int | None = None
    scheduled_time: datetime | None = None
    published_time: datetime | None = None

    @field_serializer('approved_at', 'scheduled_time', 'published_time', 'evergreen_last_recycled_at', when_used='json')
    def serialize_timestamp(self, value: datetime | None):
        value = as_utc(value)
        return value.isoformat() if value else None


class PostUpdateRequest(StrictBaseModel):
    expected_revision: int | None = Field(default=None, ge=1)
    content: str | None = Field(default=None, max_length=63206)
    media_url: str | None = None
    media_urls: list[str] | None = Field(default=None, max_length=10)
    content_type: str | None = Field(default=None, max_length=50)
    scheduled_time: datetime | None = None
    post_status: str | None = Field(default=None, max_length=50)
    approved: bool | None = None

    _scheduled = field_validator('scheduled_time')(validate_scheduled_time)
    _media_url = field_validator('media_url')(optional_media_url)
    _media_urls = field_validator('media_urls')(
        lambda urls: [validate_media_url(u) for u in urls] if urls else urls)


class PostReconcileRequest(StrictBaseModel):
    outcome: Literal["published", "not_published"]
    checked_on_facebook: Literal[True]
    platform_post_id: str | None = Field(default=None, min_length=1, max_length=128)
    published_time: datetime | None = None

    _to_utc = field_validator('published_time')(as_utc)
