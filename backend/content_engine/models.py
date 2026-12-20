from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field
from backend.validation import StrictBaseModel


Platform = Literal["facebook"]
ContentType = Literal[
    "text_post",
    "image_post",
    "meme_post",
    "quote_image",
    "carousel_post",
    "story_image",
    "reel_script",
    "hashtags",
    "caption",
    "comment_reply",
    "outreach_comment",
]


class ViralPostSpec(StrictBaseModel):
    """
    The spec you provided (hook + insight + CTA) generalized into a reusable schema.
    """

    topic: str
    tone: list[str] = Field(default_factory=lambda: ["funny", "engaging", "short"])
    include_hook: bool = True
    include_insight: bool = True
    include_call_to_action: bool = True
    include_question: bool = True


class ContentRequest(StrictBaseModel):
    agent_id: int
    platform: Platform = "facebook"
    content_type: ContentType = "text_post"
    spec: ViralPostSpec

    # Optional: constrain output
    max_chars: int | None = 600
    # P4 — deep video template key (e.g. "zack-d-style"). When set, the
    # template's prompt block is composed into the system prompt and the
    # render uses its pipeline. Unknown keys raise ValueError.
    video_template: str | None = None
    # Skill injection (2026-12-20): any template id (video, motion,
    # quote, carousel, story, series) whose skill must govern this
    # generation. The engine resolves it through
    # backend.skill_injection and injects the skill block into the
    # system prompt for every provider; unknown ids raise before any
    # provider call or quota spend. ``video_template`` is the older
    # spelling for deep video templates and still works.
    template_id: str | None = None


class TextPost(StrictBaseModel):
    hook: str
    insight: str
    call_to_action: str
    body: str
    hashtags: list[str] = Field(default_factory=list)


class Caption(StrictBaseModel):
    caption: str
    hashtags: list[str] = Field(default_factory=list)


class MemePost(StrictBaseModel):
    top_text: str
    bottom_text: str
    image_prompt: str
    caption: str
    hashtags: list[str] = Field(default_factory=list)


class QuoteImage(StrictBaseModel):
    quote: str
    attribution: str | None = None
    image_prompt: str
    caption: str
    hashtags: list[str] = Field(default_factory=list)


class CarouselPost(StrictBaseModel):
    title: str
    slides: list[str]
    cover_image_prompt: str | None = None
    slide_image_prompts: list[str] = Field(default_factory=list)
    caption: str
    hashtags: list[str] = Field(default_factory=list)


class ReelScript(StrictBaseModel):
    hook: str
    beats: list[str]
    call_to_action: str
    on_screen_text: list[str] = Field(default_factory=list)
    caption: str
    hashtags: list[str] = Field(default_factory=list)


class ContentResponse(StrictBaseModel):
    agent_id: int
    platform: Platform
    content_type: ContentType
    topic: str
    provider: str
    output: dict[str, Any]
    # Skill that governed this generation (id/family/hash/version),
    # stamped by the engine so a draft can be traced to its skill.
    skill: dict[str, Any] | None = None
