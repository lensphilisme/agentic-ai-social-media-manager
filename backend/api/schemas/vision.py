from __future__ import annotations

from pydantic import Field
from backend.validation import StrictBaseModel


class VisionImageInput(StrictBaseModel):
    """
    Gemini vision input.

    Provide exactly one of:
    - image_url (http/https)
    - image_b64 (base64-encoded bytes, no data: prefix)
    """

    image_url: str | None = Field(default=None, max_length=2048, description="Public URL to an image (http/https)")
    image_b64: str | None = Field(default=None, max_length=12 * 1024 * 1024, description="Base64 image bytes (no data: prefix)")
    mime_type: str | None = Field(default=None, max_length=128, description="Optional MIME type override, e.g. image/png")


class CaptionImageRequest(VisionImageInput):
    prompt: str = Field(default="Caption this image.", max_length=10000, description="Instruction to Gemini")


class CaptionImageResponse(StrictBaseModel):
    caption: str
    raw_text: str


class ObjectDetectRequest(VisionImageInput):
    prompt: str = Field(
        max_length=10000,
        default=(
            "Detect all prominent items in the image. "
            "Return JSON only as a list of objects with keys: label (string), box_2d "
            "(array [ymin, xmin, ymax, xmax] normalized to 0-1000)."
        ),
        description="Instruction to Gemini (must request JSON-only output).",
    )


class DetectedObject(StrictBaseModel):
    label: str
    box_2d: list[int]


class ObjectDetectResponse(StrictBaseModel):
    items: list[DetectedObject]


class SegmentationRequest(VisionImageInput):
    prompt: str = Field(
        max_length=10000,
        default=(
            "Give the segmentation masks for the most prominent items in the image. "
            "Return JSON only as a list. Each item must contain: label (string), box_2d "
            "(array [y0, x0, y1, x1] normalized to 0-1000), and mask (data:image/png;base64,...)."
        ),
        description="Instruction to Gemini (must request JSON-only output).",
    )


class SegmentationMask(StrictBaseModel):
    label: str
    box_2d: list[int]
    mask: str


class SegmentationResponse(StrictBaseModel):
    items: list[SegmentationMask]

