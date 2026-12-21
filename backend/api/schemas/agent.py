from __future__ import annotations

import json
import math
from typing import Annotated

from pydantic import Field, model_validator
from backend.validation import StrictBaseModel, validate_posting_schedule


class _AgentInput(StrictBaseModel):
    @model_validator(mode="before")
    @classmethod
    def validate_configuration(cls, values):
        if not isinstance(values, dict):
            return values
        if any(value is None for value in values.values()):
            raise ValueError("Agent fields cannot be null; omit unchanged fields")
        limits = {"posting_frequency": (1, 48), "hashtags_per_post": (0, 30),
                  "max_replies_per_hour": (0, 300), "max_likes_per_hour": (0, 1000),
                  "pin_min_like_count": (0, 1000000), "pin_top_n": (1, 1),
                  "story_delay_seconds": (0, 300), "recent_headlines_days": (1, 30)}
        for field, (low, high) in limits.items():
            if field in values:
                try:
                    v = float(values[field])
                except (TypeError, ValueError):
                    raise ValueError(f"{field} must be an integer")
                if not math.isfinite(v) or not v.is_integer() or not low <= v <= high:
                    raise ValueError(f"{field} must be between {low} and {high}")
        if "name" in values and (not str(values["name"]).strip() or len(str(values["name"])) > 255):
            raise ValueError("Agent name must contain 1 to 255 characters")
        if "caption_language" in values:
            from backend.content_engine.language import validate_language
            values["caption_language"] = validate_language(values["caption_language"])
        # isinstance guards: unhashable values ([], {}) used to raise
        # TypeError out of the set-membership check -> bare 500.
        if "status" in values and (not isinstance(values["status"], str)
                                   or values["status"] not in {"active", "paused", "inactive"}):
            raise ValueError("status must be active, paused, or inactive")
        if "story_template" in values and (not isinstance(values["story_template"], str)
                                           or values["story_template"] not in {"twitter_light", "twitter_dark", "text_only", "story_9_16", "story_headline"}):
            raise ValueError("Invalid story template")
        for field in ("content_mix", "content_types", "template_mix", "quote_template_mix"):
            mix = values.get(field)
            if mix is None:
                continue
            if not isinstance(mix, dict) or len(mix) > 50:
                raise ValueError(f"{field} must be a weight mapping with at most 50 entries")
            if any(not isinstance(k, str) or len(k) > 128 for k in mix):
                raise ValueError(f"{field} keys must be at most 128 characters")
            for weight in mix.values():
                # bool is an int subclass: {"memes": true} is not weight 1.
                if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight) or not 0 <= weight <= 100000:
                    raise ValueError(f"{field} weights must be finite nonnegative numbers")
        validate_posting_schedule(values.get("posting_schedule", {}))
        guardrails = values.get("guardrails", {})
        if not isinstance(guardrails, dict) or len(guardrails) > 100:
            raise ValueError("guardrails must be an object with at most 100 entries")
        try:
            if len(json.dumps(guardrails)) > 32_768:
                raise ValueError("guardrails is too large")
        except (TypeError, RecursionError):
            raise ValueError("guardrails must be JSON data") from None
        # Known boolean guardrails: 0/1 is not a boolean here (readers
        # check `is True` / isinstance bool, so 1 silently did nothing).
        for key in ("instagram_crosspost", "preview_mode",
                    "caption_ab_auto_apply", "require_human_approval",
                    "ab_auto_apply", "ab_auto_apply_opt_out"):
            if key in guardrails and not isinstance(guardrails[key], bool):
                raise ValueError(f"{key} must be a boolean")
        if "page_ids" in values:
            page_ids = values["page_ids"]
            if (
                not isinstance(page_ids, list)
                or len(page_ids) > 50
                or any(not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0 for pid in page_ids)
            ):
                raise ValueError("page_ids must be a list of up to 50 positive page ids")
        return values


class AgentCreateRequest(_AgentInput):
    user_id: int = Field(..., description="Owner user id (MVP: no auth yet)")
    # Multi-page selection: every Page this agent feeds. First selected
    # is the primary. Legacy single-page clients may send only page_id.
    page_ids: list[int] = Field(default_factory=list, max_length=50, description="Internal Pages.id list the agent feeds")
    page_id: int | None = Field(default=None, description="Legacy primary Pages.id (compat)")

    @model_validator(mode="after")
    def _require_a_page(self):
        if not self.page_ids and not self.page_id:
            raise ValueError("Select at least one connected Facebook Page (page_ids)")
        return self

    def selected_page_ids(self) -> list[int]:
        """Requested selection, primary first, duplicates removed."""
        wanted = list(dict.fromkeys(int(pid) for pid in self.page_ids))
        if self.page_id and int(self.page_id) not in wanted:
            wanted.insert(0, int(self.page_id))
        return wanted

    name: str = Field(max_length=255)
    description: str = Field(default="", max_length=10_000)
    niche: str = Field(default="", max_length=255)
    personality: str = Field(default="", max_length=500)
    tone: str = Field(default="", max_length=255)
    writing_style: str = Field(default="", max_length=255)
    instructions: str = Field(default="", max_length=20_000)
    posting_frequency: int = 1
    content_mix: dict = Field(default_factory=dict)
    posting_schedule: dict = Field(default_factory=dict)
    hashtags_strategy: str = Field(default="", max_length=255)
    permanent_hashtags: list[Annotated[str, Field(max_length=100)]] = Field(default_factory=list, max_length=30, description="Hashtags appended to every post")
    hashtag_bank: list[Annotated[str, Field(max_length=100)]] = Field(default_factory=list, max_length=200, description="Hashtag group/bank to sample from per post")
    hashtags_per_post: int = Field(default=4, description="How many non-permanent hashtags to include per post")
    engagement_style: str = Field(default="", max_length=255)
    auto_reply_enabled: bool = True
    caption_language: str = Field(default="en", max_length=16)
    dm_automation_enabled: bool = False
    max_replies_per_hour: int = 15

    autolike_enabled: bool = True
    like_comments_enabled: bool = True
    max_likes_per_hour: int = 60

    pin_enabled: bool = False
    pin_min_like_count: int = 3
    pin_top_n: int = 1
    guardrails: dict = Field(default_factory=dict)
    preferred_templates: list[Annotated[str, Field(max_length=128)]] = Field(default_factory=list, max_length=100, description="Picker-selected template ids across all families (quote/carousel/video/motion/story)")
    template_mix: dict = Field(default_factory=dict, description="Weighted template mix for text posts")
    quote_template_mix: dict = Field(default_factory=dict, description="Weighted template mix for quote images")
    story_enabled: bool = Field(default=False, description="If true, this agent can publish Facebook Page Stories (photo stories).")
    instagram_crosspost_enabled: bool = Field(default=True, description="Cross-post feed posts to the Page's linked Instagram account. New agents default on.")
    story_share_all_posts: bool = Field(default=False, description="If true, every published feed post will also be cross-posted to Stories.")
    story_delay_seconds: int = Field(default=20, description="Delay between feed publish and story publish (best-effort).")
    story_template: str = Field(default="twitter_dark", max_length=50, description="Render template used to create a story snapshot when needed (twitter_light|twitter_dark|text_only).")
    recent_headlines_days: int = Field(default=10, description="How many days of recently-used headline cache to keep (7-14 recommended).")
    # Backward compatibility (older clients may send this)
    content_types: dict = Field(default_factory=dict)
    status: str = Field(default="paused", max_length=50)


class AgentResponse(StrictBaseModel):
    id: int
    user_id: int
    page_id: int
    page_ids: list[int] = Field(default_factory=list)
    name: str
    description: str
    niche: str = ""
    personality: str
    tone: str
    writing_style: str
    instructions: str
    posting_frequency: int
    content_mix: dict
    posting_schedule: dict
    hashtags_strategy: str
    permanent_hashtags: list[str]
    hashtag_bank: list[str]
    hashtags_per_post: int
    engagement_style: str
    auto_reply_enabled: bool
    caption_language: str = Field(default="en", max_length=16)
    dm_automation_enabled: bool = False
    max_replies_per_hour: int
    autolike_enabled: bool
    like_comments_enabled: bool
    max_likes_per_hour: int
    pin_enabled: bool
    pin_min_like_count: int
    pin_top_n: int
    guardrails: dict
    preferred_templates: list[str] = Field(default_factory=list)
    template_mix: dict
    quote_template_mix: dict
    story_enabled: bool
    instagram_crosspost_enabled: bool | None = None
    story_share_all_posts: bool
    story_delay_seconds: int
    story_template: str
    recent_headlines_days: int
    content_types: dict
    status: str


class AgentSummaryResponse(StrictBaseModel):
    """Wave 46 list/picker shape (``GET /agents?summary=true``).

    Only the fields list and picker surfaces render: identity, Page
    links, the list-card copy (description/personality/tone), status,
    frequency, the two automation toggles other panels read, story
    flags, and trimmed ``posting_schedule``/``guardrails`` (timezone /
    preview_mode only). The full config (instructions, mixes, hashtag
    bank, template picks, limits) stays on the default list response
    and ``GET /agents/{id}`` — never seed an editor from a summary row.
    """

    id: int
    user_id: int
    page_id: int
    page_ids: list[int] = Field(default_factory=list)
    name: str
    description: str
    niche: str = ""
    personality: str
    tone: str
    posting_frequency: int
    posting_schedule: dict = Field(default_factory=dict)
    auto_reply_enabled: bool
    dm_automation_enabled: bool = False
    guardrails: dict = Field(default_factory=dict)
    story_enabled: bool = False
    story_share_all_posts: bool = False
    status: str


class AgentUpdateRequest(_AgentInput):
    # Replace the agent's selected Pages (first = primary). Omit to keep.
    page_ids: list[int] | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    niche: str | None = Field(default=None, max_length=255)
    personality: str | None = Field(default=None, max_length=500)
    tone: str | None = Field(default=None, max_length=255)
    writing_style: str | None = Field(default=None, max_length=255)
    instructions: str | None = Field(default=None, max_length=20_000)
    posting_frequency: int | None = None
    content_mix: dict | None = None
    posting_schedule: dict | None = None
    hashtags_strategy: str | None = Field(default=None, max_length=255)
    permanent_hashtags: list[Annotated[str, Field(max_length=100)]] | None = Field(default=None, max_length=30)
    hashtag_bank: list[Annotated[str, Field(max_length=100)]] | None = Field(default=None, max_length=200)
    hashtags_per_post: int | None = None
    engagement_style: str | None = Field(default=None, max_length=255)
    auto_reply_enabled: bool | None = None
    caption_language: str | None = Field(default=None, max_length=16)
    dm_automation_enabled: bool | None = None
    max_replies_per_hour: int | None = None
    autolike_enabled: bool | None = None
    like_comments_enabled: bool | None = None
    max_likes_per_hour: int | None = None
    pin_enabled: bool | None = None
    pin_min_like_count: int | None = None
    pin_top_n: int | None = None
    guardrails: dict | None = None
    preferred_templates: list[Annotated[str, Field(max_length=128)]] | None = Field(default=None, max_length=100)
    template_mix: dict | None = None
    quote_template_mix: dict | None = None
    story_enabled: bool | None = None
    instagram_crosspost_enabled: bool | None = None
    story_share_all_posts: bool | None = None
    story_delay_seconds: int | None = None
    story_template: str | None = Field(default=None, max_length=50)
    recent_headlines_days: int | None = None
    # Backward compatibility (older clients may still patch this)
    content_types: dict | None = None
    status: str | None = Field(default=None, max_length=50)
