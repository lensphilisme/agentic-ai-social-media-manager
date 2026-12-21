from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from backend.validation import StrictBaseModel, as_utc, validate_http_url

# 0=low 1=normal 2=high 3=urgent; higher sorts first in priority order.
Priority = Literal[0, 1, 2, 3]


class EngagementTaskCreateRequest(StrictBaseModel):
    user_id: int = Field(..., description="Owner user id (rewritten from the session)")
    agent_id: int
    # Wave 68: these were unbounded — a 200k platform/label was stored
    # verbatim (and echoed in every list response).
    platform: str = Field(default="facebook", max_length=50)
    action_type: str = Field(..., max_length=50,
                             description="like|comment|follow|share|group_post")
    target_url: str
    target_label: str | None = Field(default=None, max_length=255)
    scheduled_at: datetime | None = None
    priority: Priority = 1

    _target = field_validator('target_url')(validate_http_url)
    _scheduled = field_validator('scheduled_at')(as_utc)


class EngagementTaskResponse(StrictBaseModel):
    id: int
    user_id: int
    agent_id: int
    platform: str
    action_type: str
    target_url: str
    target_label: str | None = None
    status: str  # proposed|approved|done|skipped|failed
    priority: int = 1
    suggested_text: str | None = None
    approved_text: str | None = None
    scheduled_at: datetime | None = None
    approved_at: datetime | None = None
    completed_at: datetime | None = None
    attempt_count: int = 0
    last_error: str | None = None
    last_attempt_at: datetime | None = None
    next_retry_at: datetime | None = None
    created_at: datetime


class EngagementTaskApproveRequest(StrictBaseModel):
    approved_text: str | None = Field(default=None, max_length=5000)
    scheduled_at: datetime | None = None
    priority: Priority | None = None

    _scheduled = field_validator('scheduled_at')(as_utc)


class EngagementTaskCompleteRequest(StrictBaseModel):
    status: str = Field("done", max_length=50, description="done|skipped")


class EngagementTaskUpdateRequest(StrictBaseModel):
    priority: Priority | None = None
    approved_text: str | None = Field(default=None, max_length=5000)
    scheduled_at: datetime | None = None
    target_label: str | None = Field(default=None, max_length=255)

    _scheduled = field_validator('scheduled_at')(as_utc)


class EngagementTaskFailRequest(StrictBaseModel):
    error: str = Field(min_length=1, max_length=1000)
    retry_in_minutes: int | None = Field(default=None, ge=1, le=7 * 24 * 60)


class EngagementTaskRetryRequest(StrictBaseModel):
    scheduled_at: datetime | None = None

    _scheduled = field_validator('scheduled_at')(as_utc)


class EngagementBulkActionRequest(StrictBaseModel):
    task_ids: list[int] = Field(min_length=1, max_length=100)
    action: Literal['approve', 'done', 'skipped', 'retry', 'priority']
    priority: Priority | None = None


class EngagementBulkResult(StrictBaseModel):
    task_id: int
    ok: bool
    detail: str


class EngagementBulkActionResponse(StrictBaseModel):
    results: list[EngagementBulkResult]
    changed: int = 0
    failed: int = 0


class EngagementSuggestTextRequest(StrictBaseModel):
    regenerate: bool = False


class EngagementBulkScheduleRequest(StrictBaseModel):
    user_id: int = Field(..., description="Owner user id (rewritten from the session)")
    agent_id: int
    platform: str = Field(default="facebook", max_length=50)
    action_type: str = Field("follow", max_length=50,
                             description="follow|like|comment|share|group_post")
    target_urls: list[str] = Field(..., max_length=100, description="List of target URLs to schedule (max 100 per batch)")
    # Wave 30: optional labels parallel to target_urls (CSV import
    # "url,label"); missing/short list means unlabeled.
    target_labels: list[str | None] | None = Field(default=None, max_length=100)
    start_at: datetime | None = None
    interval_minutes: int = Field(60, ge=10, le=24 * 60, description="Spacing between actions")
    priority: Priority = 1

    _targets = field_validator('target_urls')(lambda urls: [validate_http_url(u) for u in urls])

    @field_validator('target_labels')
    @classmethod
    def _labels_capped(cls, labels):
        if labels and any(label is not None and len(label) > 255
                          for label in labels):
            raise ValueError("Target labels must be at most 255 characters")
        return labels
    _start = field_validator('start_at')(as_utc)


class EngagementBulkSuggestRequest(StrictBaseModel):
    task_ids: list[int] = Field(min_length=1, max_length=25)
    regenerate: bool = False


class EngagementBulkSuggestResult(StrictBaseModel):
    task_id: int
    ok: bool
    detail: str
    suggested_text: str | None = None


class EngagementBulkSuggestResponse(StrictBaseModel):
    results: list[EngagementBulkSuggestResult]
    generated: int = 0
    failed: int = 0
