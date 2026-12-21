from __future__ import annotations

from pydantic import Field
from backend.validation import StrictBaseModel


class GeminiVideoInput(StrictBaseModel):
    """
    Gemini video understanding input.

    Provide exactly one of:
    - video_url (http/https)
    - video_b64 (base64-encoded bytes, no data: prefix)
    - video_file_uri (Gemini Files API uri)
    """

    video_url: str | None = Field(default=None, max_length=2048, description="Public URL to a video (http/https)")
    video_b64: str | None = Field(default=None, max_length=12 * 1024 * 1024, description="Base64 video bytes (no data: prefix)")
    video_file_uri: str | None = Field(default=None, max_length=2048, description="Gemini Files API file uri")
    mime_type: str | None = Field(default=None, max_length=128, description="Optional MIME type override, e.g. video/mp4")


class VideoUnderstandRequest(GeminiVideoInput):
    prompt: str = Field(default="Describe this video.", max_length=10000, description="Instruction to Gemini")
    response_mime_type: str = Field(default="text/plain", max_length=128, description="text/plain or application/json")
    system_instruction: str | None = Field(default=None, max_length=10000, description="Optional system instruction")
    prefer_file_api: bool = Field(
        default=False, description="If true, forces Files API upload even if the video could fit inline."
    )


class VideoUnderstandResponse(StrictBaseModel):
    text: str
    raw_text: str


class VeoMediaInput(StrictBaseModel):
    """
    Veo media input. Provide exactly one of url, b64, or file_uri.
    """

    url: str | None = Field(default=None, max_length=2048, description="Public URL (http/https)")
    b64: str | None = Field(default=None, max_length=12 * 1024 * 1024, description="Base64 bytes (no data: prefix)")
    file_uri: str | None = Field(default=None, max_length=2048, description="Gemini Files API file uri")
    mime_type: str | None = Field(default=None, max_length=128, description="Optional MIME type override")


class VeoReferenceImageInput(StrictBaseModel):
    image: VeoMediaInput
    reference_type: str = Field(default="asset", max_length=32, description="asset or style (Veo 3.1 reference images)")


class VeoGenerateRequest(StrictBaseModel):
    prompt: str = Field(max_length=10000)
    model: str | None = Field(default=None, max_length=128, description="Overrides default Veo model from settings")
    aspect_ratio: str | None = Field(default=None, max_length=16, description='e.g. "16:9" or "9:16"')
    resolution: str | None = Field(default=None, max_length=16, description='e.g. "720p", "1080p", or "4k"')
    duration_seconds: int | None = Field(default=None, ge=1, le=60, description="4, 6, or 8 (model-dependent)")
    seed: int | None = Field(default=None, ge=0, le=4294967295, description="Seed (best-effort determinism on Veo 3 models)")
    person_generation: str | None = Field(
        default=None, max_length=32,
        description='e.g. "allow_all" or "allow_adult" (region/model dependent)',
    )

    # Image-to-video / first frame
    image: VeoMediaInput | None = None
    # Interpolation end frame
    last_frame: VeoMediaInput | None = None
    # Reference images (Veo 3.1 only)
    reference_images: list[VeoReferenceImageInput] | None = Field(default=None, max_length=4)
    # Video extension input (Veo 3.1 only)
    video: VeoMediaInput | None = None

    prefer_file_api: bool = Field(
        default=False, description="If true, forces Files API upload for inputs even when inline would fit."
    )


class VeoGenerateResponse(StrictBaseModel):
    operation_name: str
    done: bool = False
    raw_operation: dict


class VeoOperationStatusResponse(StrictBaseModel):
    operation_name: str
    done: bool
    video_uris: list[str] = Field(default_factory=list)
    raw_operation: dict


class VeoWaitRequest(StrictBaseModel):
    operation_name: str = Field(max_length=512)
    max_wait_seconds: int = Field(default=600, ge=1, le=3600, description="Max time to block waiting for completion")
    poll_interval_seconds: int = Field(default=10, ge=1, le=300, description="Polling interval")


class VeoDownloadAndStoreRequest(StrictBaseModel):
    video_uri: str | None = Field(default=None, max_length=2048, description="Direct URI to a Veo-generated video")
    operation_name: str | None = Field(default=None, max_length=512, description="Operation name to resolve into video uri(s)")
    agent_id: int | None = Field(default=None, description="Optional agent id to associate the stored asset")


class VeoDownloadAndStoreResponse(StrictBaseModel):
    asset_id: int | None = None
    url: str
    bytes_len: int
    video_uri: str | None = None
