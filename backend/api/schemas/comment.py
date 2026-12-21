from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_serializer
from backend.validation import StrictBaseModel
from typing import Annotated, Literal
from backend.api.schemas.post import as_utc


class CommentResponse(StrictBaseModel):
    id: int
    post_id: int
    agent_id: int | None = None
    comment_id: str
    parent_comment_id: str | None = None
    author: str | None = None
    content: str
    # sentiment is the true label (positive|negative|neutral); category is
    # positive|question|criticism|spam|general. Both are derived for legacy
    # rows that only stored the category in the old sentiment column.
    sentiment: str | None = None
    category: str | None = None
    classification_confidence: float | None = None
    reply_status: str
    like_count: int
    pinned: bool
    suggested_reply: str | None = None
    approved_reply: str | None = None
    platform_reply_id: str | None = None
    replied_at: datetime | None = None
    reply_error: str | None = None
    created_at: datetime

    @field_serializer('replied_at', 'created_at', when_used='json')
    def serialize_timestamp(self, value: datetime | None):
        value = as_utc(value)
        return value.isoformat() if value else None


class SuggestReplyResponse(StrictBaseModel):
    comment_id: int
    suggested_reply: str


class SuggestReplyJobRequest(StrictBaseModel):
    comment_id: int = Field(gt=0)


class ApproveReplyRequest(StrictBaseModel):
    reply: str | None = Field(default=None, max_length=5000)
    replace: bool = False


class SuggestRepliesBatchRequest(StrictBaseModel):
    comment_ids: list[int] = Field(max_length=25)
    regenerate: bool = False


class SuggestReplyFailure(StrictBaseModel):
    comment_id: int
    detail: str


class SuggestRepliesBatchResponse(StrictBaseModel):
    results: list[SuggestReplyResponse]
    # Wave 30: per-item failures (not found / no longer editable /
    # provider error). One bad comment no longer aborts the batch and
    # silently discards the drafts already generated.
    failures: list[SuggestReplyFailure] = Field(default_factory=list)


class ReplyReconcileRequest(StrictBaseModel):
    checked_on_facebook: Literal[True]
    outcome: Literal['replied', 'not_replied']
    platform_reply_id: str | None = Field(default=None, min_length=1, max_length=128)


class BulkCommentActionRequest(StrictBaseModel):
    comment_ids: list[int] = Field(min_length=1, max_length=50)
    action: Literal['approve', 'ignore']


class BulkCommentResult(StrictBaseModel):
    comment_id: int
    ok: bool
    detail: str


class BulkCommentActionResponse(StrictBaseModel):
    results: list[BulkCommentResult]
    sent: int = 0
    ignored: int = 0
    failed: int = 0


class QuietHours(StrictBaseModel):
    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    timezone: str = Field(default="UTC", max_length=64)


class AutoReplyRules(StrictBaseModel):
    enabled: bool = False
    categories: list[Literal['positive', 'question', 'criticism', 'spam', 'general']] = Field(
        default_factory=lambda: ['positive', 'question'], max_length=5)
    keywords: list[Annotated[str, Field(max_length=100)]] = Field(default_factory=list, max_length=50)
    exclude_keywords: list[Annotated[str, Field(max_length=100)]] = Field(default_factory=list, max_length=50)
    min_confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    quiet_hours: QuietHours | None = None
    max_per_hour: int | None = Field(default=None, ge=1, le=500)


class AutoReplyRulesResponse(StrictBaseModel):
    agent_id: int
    auto_reply_enabled: bool
    rules: AutoReplyRules
    # Wave 30: dead-rule / won't-send explanations for the editor.
    warnings: list[str] = Field(default_factory=list)


class CommentAuditEntry(StrictBaseModel):
    id: int
    agent_id: int
    comment_id: int | None = None
    action_type: str
    detail: dict = Field(default_factory=dict)
    created_at: datetime

    @field_serializer('created_at', when_used='json')
    def serialize_timestamp(self, value: datetime | None):
        value = as_utc(value)
        return value.isoformat() if value else None
