"""Phase 2 — influencer (Agent) API schemas.

An influencer IS an Agent (see PHASE2.md for the decision): the existing
Agent model already carries persona, tone, schedule and template mixes. The
Phase 2 additions are: ``niche``, Eliza-style ``persona`` JSON,
``preferred_templates``, and the many-to-many ``page_ids`` selection.
"""
from __future__ import annotations

from pydantic import Field, model_validator
from backend.validation import StrictBaseModel, validate_posting_schedule


class PageRef(StrictBaseModel):
    id: int
    platform: str
    page_name: str | None = None
    page_id: str | None = None


class _ScheduleChecked(StrictBaseModel):
    """posting_schedule gets the agent schema's policy (wave 12):
    previously stored raw, so {"posts_per_day": true} meant 1/day."""

    @model_validator(mode="before")
    @classmethod
    def _check_schedule(cls, values):
        if isinstance(values, dict) and "posting_schedule" in values:
            validate_posting_schedule(values["posting_schedule"])
        return values


class InfluencerCreateRequest(_ScheduleChecked):
    user_id: int
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    niche: str = ""
    persona: dict = Field(default_factory=dict)
    page_ids: list[int] = Field(..., min_length=1, max_length=100)
    preferred_templates: list[str] = Field(default_factory=list, max_length=100)
    template_colors: dict = Field(default_factory=dict)
    # Caption style editor — per-template overrides, keyed by video-template
    # key (+ optional "default"); empty = AI/template defaults.
    caption_styles: dict = Field(default_factory=dict)
    watermark_enabled: bool = True
    watermark_text: str = ""
    watermark_position: str = "bottom-right"
    watermark_logo: str = ""
    personality: str = ""
    tone: str = ""
    writing_style: str = ""
    posting_frequency: int = Field(default=1, ge=1, le=48)
    posting_schedule: dict = Field(default_factory=dict)
    instagram_crosspost_enabled: bool = True


class InfluencerUpdateRequest(_ScheduleChecked):
    # Wave 10 fuzz: explicit nulls used to be setattr onto NOT NULL
    # agent columns and 500 on commit. Omit a field to leave it
    # unchanged (same rule as AgentUpdateRequest).
    @model_validator(mode="before")
    @classmethod
    def _reject_nulls(cls, values):
        if isinstance(values, dict) and any(v is None for v in values.values()):
            raise ValueError("Influencer fields cannot be null; omit unchanged fields")
        return values

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    niche: str | None = None
    persona: dict | None = None
    page_ids: list[int] | None = Field(default=None, min_length=1, max_length=100)
    preferred_templates: list[str] | None = Field(default=None, max_length=100)
    template_colors: dict | None = None
    caption_styles: dict | None = None
    watermark_enabled: bool | None = None
    watermark_text: str | None = None
    watermark_position: str | None = None
    watermark_logo: str | None = None
    personality: str | None = None
    tone: str | None = None
    writing_style: str | None = None
    posting_frequency: int | None = Field(default=None, ge=1, le=48)
    posting_schedule: dict | None = None
    status: str | None = None
    instagram_crosspost_enabled: bool | None = None


class PageSelectionRequest(StrictBaseModel):
    page_ids: list[int] = Field(..., min_length=1, max_length=100)


class TemplatesRequest(StrictBaseModel):
    preferred_templates: list[str] = Field(default_factory=list, max_length=100)


class ScheduleRequest(_ScheduleChecked):
    posting_frequency: int | None = Field(default=None, ge=1, le=48)
    posting_schedule: dict | None = None


class ScreenshotRequest(StrictBaseModel):
    url: str = Field(..., min_length=1)
    caption: str = Field(..., min_length=1)
    # Author handle, only needed when it cannot be derived from the URL.
    handle: str | None = None


class InfluencerResponse(StrictBaseModel):
    id: int
    user_id: int
    page_id: int
    page_ids: list[int]
    pages: list[PageRef]
    name: str
    description: str
    niche: str
    persona: dict
    preferred_templates: list[str]
    template_colors: dict = Field(default_factory=dict)
    caption_styles: dict = Field(default_factory=dict)
    watermark_enabled: bool = True
    watermark_text: str = ""
    watermark_position: str = "bottom-right"
    watermark_logo: str = ""
    personality: str
    tone: str
    writing_style: str
    posting_frequency: int
    posting_schedule: dict
    status: str
    instagram_crosspost_enabled: bool | None = None
