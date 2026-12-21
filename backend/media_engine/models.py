from __future__ import annotations

from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, field_validator
from backend.validation import StrictBaseModel


MediaKind = Literal[
    "quote_image",
    "meme",
    "infographic",
    "carousel_slide",
    "twitter_style",
    # Phase 2 Pillow templates (local render, no provider keys).
    "headline_card",
    "list_card",
]


MediaProvider = Literal["render", "openai", "stable_diffusion", "gemini", "imagen", "stability"]


class MediaGenerateRequest(StrictBaseModel):
    agent_id: int
    kind: MediaKind

    # Inputs: we keep this flexible per format.
    title: str | None = Field(default=None, max_length=1000)
    text: str | None = Field(default=None, max_length=10000)
    top_text: str | None = Field(default=None, max_length=1000)
    bottom_text: str | None = Field(default=None, max_length=1000)
    attribution: str | None = Field(default=None, max_length=255)

    # Optional template/style controls (primarily for twitter_style)
    template: str | None = Field(default=None, max_length=255, description="Template variant, e.g. twitter_light or twitter_dark")
    display_name: str | None = Field(default=None, max_length=255, description="Display name for social-card templates")
    handle: str | None = Field(default=None, max_length=255, description="@handle for social-card templates")
    verified: bool | None = Field(default=None, description="Verified badge toggle for social-card templates")
    timestamp_text: str | None = Field(default=None, max_length=255, description="Footer timestamp, e.g. '11 May 2021'")

    # List-card items (phase 2 "list_card" kind; ignored by other kinds).
    items: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=20)

    # Optional: override generation prompt (for SD / DALL·E)
    image_prompt: str | None = Field(default=None, max_length=10000)
    provider: MediaProvider = "render"
    model: str | None = Field(default=None, max_length=255, description="Optional provider model override (e.g. imagen-4.0-generate-001)")
    size: str = Field(default="1024x1024", max_length=32, description="Size string, e.g. 1024x1024")  # wave114: was unbounded

    @field_validator("size")
    @classmethod
    def bounded_size(cls, size: str) -> str:
        try:
            w, h = [int(x) for x in size.lower().split("x")]
        except (ValueError, TypeError):
            raise ValueError("size must use WIDTHxHEIGHT")
        if not 64 <= w <= 4096 or not 64 <= h <= 4096 or w * h > 16777216:
            raise ValueError("Image dimensions must be between 64 and 4096 pixels")
        return f"{w}x{h}"

    # Imagen-only (ignored by other providers)
    number_of_images: int = Field(default=1, ge=1, le=4, description="For Imagen: 1 to 4 images per request")
    imagen_aspect_ratio: str | None = Field(
        default=None, max_length=255, description='Imagen aspect ratio: "1:1","3:4","4:3","9:16","16:9"'
    )
    imagen_image_size: str | None = Field(default=None, max_length=255, description='Imagen output size: "1K" or "2K" (model dependent)')
    imagen_person_generation: str | None = Field(
        default=None, max_length=255, description='Imagen person generation: "dont_allow","allow_adult","allow_all"'
    )

    # StabilityAI REST v2beta (ignored by other providers)
    stability_service: str | None = Field(
        default=None, max_length=255, description='Stability service: "ultra", "core", or "sd3" (defaults to settings)'
    )
    stability_negative_prompt: str | None = Field(default=None, max_length=2000, description="Stability negative prompt")
    stability_aspect_ratio: str | None = Field(
        default=None, max_length=255, description='Stability aspect ratio: "16:9","1:1","21:9","2:3","3:2","4:5","5:4","9:16","9:21"'
    )
    stability_seed: int | None = Field(default=None, ge=0, le=4294967295, description="Stability seed (0 or omit for random)")
    stability_output_format: str | None = Field(default=None, max_length=255, description='Stability output format: "png","jpeg","webp"')
    stability_style_preset: str | None = Field(default=None, max_length=255, description="Stability style preset")
    # Optional init image (Ultra supports; SD3 supports with image-to-image mode)
    stability_image_url: str | None = Field(default=None, max_length=2048, description="Init image URL (http/https)")
    stability_image_b64: str | None = Field(default=None, max_length=12 * 1024 * 1024, description="Init image bytes (base64, no data: prefix)")
    stability_image_mime_type: str | None = Field(default=None, max_length=255, description="Init image MIME type (optional)")
    stability_strength: float | None = Field(default=None, ge=0, le=1, description="Init image strength/denoising (0..1)")
    # SD3-specific
    stability_mode: str | None = Field(default=None, max_length=255, description='SD3 mode: "text-to-image" or "image-to-image"')
    stability_sd3_model: str | None = Field(
        default=None, max_length=255, description='SD3 model: "sd3.5-large","sd3.5-large-turbo","sd3.5-medium","sd3.5-flash"'
    )
    stability_cfg_scale: float | None = Field(default=None, ge=1, le=10, description="SD3 cfg_scale (1..10)")

    return_b64: bool = False


class MediaAssetResponse(StrictBaseModel):
    asset_id: int
    agent_id: int
    kind: MediaKind
    provider: str
    prompt: str
    url: str | None = None
    b64_png: str | None = None


class MediaAssetBatchResponse(StrictBaseModel):
    items: list[MediaAssetResponse]
