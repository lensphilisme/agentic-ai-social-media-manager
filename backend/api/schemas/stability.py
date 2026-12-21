from __future__ import annotations

from pydantic import Field
from backend.validation import StrictBaseModel


class StabilityImageInput(StrictBaseModel):
    """
    Provide exactly one of:
    - image_url (http/https)
    - image_b64 (base64 bytes, no data: prefix)
    """

    image_url: str | None = Field(default=None, max_length=2048, description="Public URL to an image (http/https)")
    image_b64: str | None = Field(default=None, max_length=12 * 1024 * 1024, description="Base64 image bytes (no data: prefix)")
    mime_type: str | None = Field(default=None, max_length=128, description="Optional MIME type override, e.g. image/png")


class RemoveBackgroundRequest(StrictBaseModel):
    agent_id: int | None = Field(default=None, description="Optional agent id to associate the stored asset")
    input: StabilityImageInput
    output_format: str = Field(default="png", max_length=16, description='png or webp (Stability remove-background)')
    return_b64: bool = False


class RemoveBackgroundResponse(StrictBaseModel):
    asset_id: int | None = None
    url: str
    content_type: str
    bytes_len: int
    b64_image: str | None = None


class ReplaceBgRelightStartRequest(StrictBaseModel):
    subject_image: StabilityImageInput
    background_prompt: str | None = Field(default=None, max_length=10000)
    background_reference: StabilityImageInput | None = None

    light_reference: StabilityImageInput | None = None
    light_source_direction: str | None = Field(default=None, max_length=64)
    light_source_strength: float | None = Field(default=None, ge=0, le=1)

    foreground_prompt: str | None = Field(default=None, max_length=10000)
    negative_prompt: str | None = Field(default=None, max_length=10000)
    preserve_original_subject: bool | None = None
    original_background_depth: float | None = Field(default=None, ge=0, le=1)
    keep_original_background: bool | None = None
    seed: int | None = Field(default=None, ge=0, le=4294967295)
    output_format: str = Field(default="png", max_length=16, description="png or webp")


class ReplaceBgRelightStartResponse(StrictBaseModel):
    job_id: str


class AsyncResultStatusResponse(StrictBaseModel):
    job_id: str
    status: str  # running|succeeded
    endpoint_used: str | None = None


class ReplaceBgRelightDownloadAndStoreRequest(StrictBaseModel):
    job_id: str = Field(max_length=128)
    agent_id: int | None = Field(default=None, description="Optional agent id to associate the stored asset")
    output_format: str = Field(default="png", max_length=16, description="png or webp")
    return_b64: bool = False


class ReplaceBgRelightDownloadAndStoreResponse(StrictBaseModel):
    asset_id: int | None = None
    url: str
    content_type: str
    bytes_len: int
    b64_image: str | None = None

