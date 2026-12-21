from __future__ import annotations

from datetime import datetime

from typing import Annotated

from pydantic import Field, model_validator
from backend.validation import StrictBaseModel


class TopicSourceCreateRequest(StrictBaseModel):
    agent_id: int
    kind: str = Field(..., max_length=16, description="seed|rss")
    config: dict = Field(default_factory=dict)
    enabled: bool = True

    @model_validator(mode="before")
    @classmethod
    def _config_bounded(cls, values):
        # Stored verbatim + echoed in source lists; cap serialized size.
        if isinstance(values, dict) and isinstance(values.get("config"), dict):
            import json
            try:
                if len(json.dumps(values["config"])) > 8192:
                    raise ValueError("config is too large")
            except (TypeError, RecursionError):
                raise ValueError("config must be JSON data") from None
        return values


class TopicSourceResponse(StrictBaseModel):
    id: int
    agent_id: int
    kind: str
    config: dict
    enabled: bool
    created_at: datetime
    last_success_at: datetime | None = None
    last_error: str | None = None
    consecutive_failures: int = 0
    next_retry_at: datetime | None = None


class TopicSourceUpdateRequest(StrictBaseModel):
    enabled: bool


class TopicCreateRequest(StrictBaseModel):
    agent_id: int
    title: str = Field(max_length=2000)
    url: str | None = Field(default=None, max_length=2048)


class SeedTopicsRequest(StrictBaseModel):
    agent_id: int
    topics: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=100)


class TopicResponse(StrictBaseModel):
    id: int
    agent_id: int
    source_id: int | None = None
    title: str = Field(max_length=2000)
    url: str | None = Field(default=None, max_length=2048)
    status: str
    published_at: datetime | None = None
    created_at: datetime


class BulkDeleteTopicsRequest(StrictBaseModel):
    agent_id: int
    topic_ids: list[int] = Field(default_factory=list, max_length=100)


class BulkRssSourcesRequest(StrictBaseModel):
    """Paste-many RSS add: one result per input URL, never all-or-nothing."""

    agent_id: int
    urls: list[Annotated[str, Field(max_length=2048)]] = Field(default_factory=list, max_length=100)
    enabled: bool = True


class BulkRssSourceResult(StrictBaseModel):
    input_url: str
    # created | duplicate | error
    status: str
    url: str | None = None
    source_id: int | None = None
    error: str | None = None


class BulkRssSourcesResponse(StrictBaseModel):
    ok: bool = True
    created: int = 0
    duplicates: int = 0
    errors: int = 0
    results: list[BulkRssSourceResult] = Field(default_factory=list)


class DiscoverRssRequest(StrictBaseModel):
    url: str = Field(max_length=2048)


class DiscoverRssCandidate(StrictBaseModel):
    url: str
    entries: int = 0
    title: str | None = None


class DiscoverRssResponse(StrictBaseModel):
    input_url: str
    best_url: str | None = None
    candidates: list[DiscoverRssCandidate] = Field(default_factory=list)


class BulkSourceActionRequest(StrictBaseModel):
    agent_id: int
    source_ids: list[int] = Field(default_factory=list, max_length=100)
    action: str = Field(max_length=16)  # enable|disable|delete|retry


class OpmlImportRequest(StrictBaseModel):
    agent_id: int
    opml: str = Field(max_length=2_000_000)
    enabled: bool = True


class TopicStatusRequest(StrictBaseModel):
    agent_id: int
    status: str = Field(max_length=16)  # new|skipped


class BulkTopicIdsRequest(StrictBaseModel):
    agent_id: int
    topic_ids: list[int] = Field(default_factory=list, max_length=100)
