from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class TopicSourceCreateRequest(BaseModel):
    agent_id: int
    kind: str = Field(..., description="seed|rss")
    config: dict = Field(default_factory=dict)
    enabled: bool = True


class TopicSourceResponse(BaseModel):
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


class TopicSourceUpdateRequest(BaseModel):
    enabled: bool


class TopicCreateRequest(BaseModel):
    agent_id: int
    title: str
    url: str | None = None


class SeedTopicsRequest(BaseModel):
    agent_id: int
    topics: list[str] = Field(default_factory=list)


class TopicResponse(BaseModel):
    id: int
    agent_id: int
    source_id: int | None = None
    title: str
    url: str | None = None
    status: str
    published_at: datetime | None = None
    created_at: datetime


class BulkDeleteTopicsRequest(BaseModel):
    agent_id: int
    topic_ids: list[int] = Field(default_factory=list)


class BulkRssSourcesRequest(BaseModel):
    """Paste-many RSS add: one result per input URL, never all-or-nothing."""

    agent_id: int
    urls: list[str] = Field(default_factory=list, max_length=100)
    enabled: bool = True


class BulkRssSourceResult(BaseModel):
    input_url: str
    # created | duplicate | error
    status: str
    url: str | None = None
    source_id: int | None = None
    error: str | None = None


class BulkRssSourcesResponse(BaseModel):
    ok: bool = True
    created: int = 0
    duplicates: int = 0
    errors: int = 0
    results: list[BulkRssSourceResult] = Field(default_factory=list)


class DiscoverRssRequest(BaseModel):
    url: str


class DiscoverRssCandidate(BaseModel):
    url: str
    entries: int = 0
    title: str | None = None


class DiscoverRssResponse(BaseModel):
    input_url: str
    best_url: str | None = None
    candidates: list[DiscoverRssCandidate] = Field(default_factory=list)
