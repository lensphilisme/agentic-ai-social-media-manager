"""Automated AI-video generation via a hosted provider (P5) — fal.ai first.

The 7 video templates carry complete AI-video prompts
(``backend/video_pipeline/video_templates.py``); this module is what
actually sends those prompts to a video model and brings back real
video. First provider: fal.ai, Wan 2.5 (``fal-ai/wan-25-preview``),
API-first, pay per output second — $0.05/s at 480p, $0.10/s at 720p,
$0.15/s at 1080p (fal's published rates; verify on fal.ai/pricing
before spending — the rates here are only used for the cost estimate
shown to the user, never for billing).

Design rules, same as the rest of the system:

- Config from env only (``FAL_API_KEY`` etc. in ``config/settings.py``).
  No key anywhere in code, no key ever invented. No key -> a clear
  error naming the missing key and where to get one, before any HTTP
  call and before any paid generation. Nothing is charged by this code
  — fal bills the key owner's account; this code only calls the API
  when the user explicitly requests a generation, and the judge gate
  (in ``backend/manual/video_service.py``) blocks a failing script
  before any paid call is made.
- Providers are engine-agnostic behind a small registry
  (``get_provider`` / ``register_provider`` / ``list_providers``,
  engine chosen by the ``AI_VIDEO_PROVIDER`` setting, default
  ``"fal"``). A provider is any object with the three-method contract
  documented in ``docs/VIDEO-ENGINES.md``: ``generate_clip`` plus the
  ``name`` / ``t2v_endpoint`` / ``i2v_endpoint`` / ``resolution``
  attributes the chaining step reads. ``FalProvider`` is the first
  engine; ``FakeProvider`` is a test-only engine that renders a short
  solid-colour clip with local FFmpeg (no network, no cost) so the
  background-job flow can be proven end to end. An unknown provider
  name, or a missing key for a real engine, raises a clear error
  naming what is missing — never a silent fallback to another engine
  or to a local render.
- Wan generates at most 5 s per clip (10 s is also offered, but 5 s
  keeps every beat the same length and chains cleanly). Long-form is
  built by *chaining*: split the script into ~5 s beats, generate one
  clip per beat, and use image-to-video with the previous clip's last
  frame as the next clip's first frame so the scene holds together.
  A single 5 s request stays a single clip.
- Every failure raises a clear error naming what failed — never a fake
  video, never a silent fallback to a local render.

fal.ai queue API (verified against fal.ai/docs 2026-11-30):
``POST https://queue.fal.run/{endpoint}`` with
``Authorization: Key <FAL_API_KEY>`` -> ``{"request_id": ...}``;
``GET .../requests/{id}/status`` -> ``{"status": "IN_QUEUE" |
"IN_PROGRESS" | "COMPLETED" | "FAILED", ...}``;
``GET .../requests/{id}`` -> ``{"video": {"url": ...}, ...}``.
T2V input: ``prompt`` (max 1500 chars), ``aspect_ratio`` (``9:16``),
``resolution`` (``480p``/``720p``/``1080p``), ``duration`` (``"5"``/``"10"``).
I2V input adds ``image_url`` (a URL or a base64 data URI — the chaining
path sends the last frame as a data URI, so no public URL is needed).
"""
from __future__ import annotations

import base64
import json
import logging
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from config.settings import settings

logger = logging.getLogger(__name__)

FAL_QUEUE_BASE = "https://queue.fal.run"
FAL_T2V_ENDPOINT_DEFAULT = "fal-ai/wan-25-preview/text-to-video"
FAL_I2V_ENDPOINT_DEFAULT = "fal-ai/wan-25-preview/image-to-video"

#: fal's published per-second rates, used ONLY for the cost estimate
#: shown to the user before/after a generation. Verify on fal.ai/pricing
#: before spending — fal bills the key owner's account, not this code.
FAL_RATES_USD_PER_SECOND: dict[str, float] = {
    "480p": 0.05,
    "720p": 0.10,
    "1080p": 0.15,
}

#: Wan 2.5 prompt cap (fal.ai docs). The template prompt blocks are
#: longer than this, so compose_generation_prompt() truncates the visual
#: part and always keeps the beat text.
MAX_PROMPT_CHARS = 1500
#: One generated clip per beat, at most this long (Wan's 5 s tier).
CLIP_SECONDS = 5.0
#: 9:16 vertical, the format every template in the bank is authored for.
ASPECT_RATIO = "9:16"

# Wording avoids the safe_error_message secret patterns ("API key:",
# "FAL_API_KEY=<...>") so this authored setup step reaches the user
# instead of the generic sanitized fallback (test_p5_ai_video).
FAL_KEY_HELP = (
    "AI video needs a fal.ai key: set FAL_API_KEY in your environment "
    "(create one in your fal.ai dashboard, then add FAL_API_KEY to "
    ".env / .env.nodocker with that value). No video was generated "
    "and nothing was charged."
)


class AIProviderError(RuntimeError):
    """A hosted AI-video call failed — the message names what failed."""


class AIProviderNotConfiguredError(AIProviderError):
    """Raised before any HTTP call when the provider key is missing."""


def estimate_cost_usd(seconds: float, resolution: str = "480p") -> float:
    """Cost estimate for ``seconds`` of generated video at ``resolution``.

    fal bills per output second; the estimate is seconds x the published
    rate. Raises ValueError for an unknown resolution tier.
    """
    if resolution not in FAL_RATES_USD_PER_SECOND:
        raise ValueError(
            f"Unknown fal resolution {resolution!r} — known: "
            f"{sorted(FAL_RATES_USD_PER_SECOND)}"
        )
    if seconds < 0:
        raise ValueError("seconds must be >= 0")
    return round(float(seconds) * FAL_RATES_USD_PER_SECOND[resolution], 4)


def compose_generation_prompt(template, beat_text: str, *,
                              max_chars: int | None = MAX_PROMPT_CHARS) -> str:
    """Compose the prompt sent to the video model for one clip.

    Skill-bypass fix (user correction, 2026-12-20): the 1500-char
    truncation below is a *fal* API cap, but it was applied to every
    provider — so the gateway/local paths received ~1,400 of the
    What-If prompt_block's 5,323 chars (FRAMING/CAMERA/LOOK/COLOUR/
    RHYTHM/SCALE TRICK/TEXT all dropped) and local-motion then
    discarded even that. ``max_chars=None`` sends the FULL
    prompt_block verbatim plus this clip's beat; only fal (the
    provider with the cap) truncates, and it logs that it did.
    """
    block = (getattr(template, "prompt_block", "") or "").strip()
    beat = (beat_text or "").strip()
    suffix = f"\nTHIS CLIP: {beat}" if beat else ""
    if max_chars is None:
        return block + suffix
    visual = block.split("\nSCRIPT:", 1)[0].strip()
    prompt = visual + suffix
    if len(prompt) > max_chars:
        logger.warning(
            "compose_generation_prompt: truncating template skill "
            "%s -> %s chars for the fal prompt cap; framing/camera/"
            "rhythm/scale-trick sections are dropped for this provider",
            len(block), max_chars)
        keep = max_chars - len(suffix) - 3
        visual = visual[:max(0, keep)].rstrip() + "..."
        prompt = visual + suffix
    return prompt[:max_chars]


def plan_clips(
    beats: list[str],
    beat_seconds: list[float],
    *,
    clip_seconds: float = CLIP_SECONDS,
    max_clips: int = 24,
) -> list[dict]:
    """Split script beats into ~5 s clips for chained generation.

    Consecutive beats are grouped so each clip's spoken span is at most
    ``clip_seconds``. A single beat longer than one clip still gets its
    own clip (``overrun_seconds`` records how much narration runs past
    the 5 s of video — the final mux uses ``-shortest``, so the audio is
    trimmed, never stretched). Raises ValueError for empty input,
    mismatched lengths, or more clips than ``max_clips`` (the safety cap
    — 24 clips is ~2 minutes of video; longer jobs must be split).
    """
    if not beats or not beat_seconds or len(beats) != len(beat_seconds):
        raise ValueError(
            "plan_clips needs a non-empty beats list with one duration per beat"
        )
    if any(s <= 0 for s in beat_seconds):
        raise ValueError("plan_clips needs every beat duration > 0")
    clips: list[dict] = []
    current: list[str] = []
    current_s = 0.0
    for beat, seconds in zip(beats, beat_seconds):
        if current and current_s + seconds > clip_seconds:
            clips.append(_finish_clip(current, current_s, clip_seconds))
            current, current_s = [], 0.0
        current.append(beat)
        current_s += seconds
    if current:
        clips.append(_finish_clip(current, current_s, clip_seconds))
    if len(clips) > max_clips:
        raise ValueError(
            f"Script needs {len(clips)} clips of {clip_seconds:g}s — over the "
            f"safety cap of {max_clips} (about {max_clips * clip_seconds:g}s of "
            "video). Split the script into shorter videos instead."
        )
    return clips


def _finish_clip(beats: list[str], spoken_s: float, clip_seconds: float) -> dict:
    return {
        "beats": list(beats),
        "text": " ".join(beats),
        "spoken_seconds": round(spoken_s, 2),
        "clip_seconds": float(clip_seconds),
        "overrun_seconds": round(max(0.0, spoken_s - clip_seconds), 2),
    }


# ---------------------------------------------------------------------------
# HTTP transport (stdlib urllib by default; injectable for tests)
# ---------------------------------------------------------------------------

class _UrllibTransport:
    """Minimal JSON-over-HTTP transport. Raises AIProviderError on failure."""

    def post_json(self, url: str, payload: dict, headers: dict, timeout: float) -> dict:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode(),
            headers={**headers, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            raise AIProviderError(
                f"fal.ai request failed (HTTP {exc.code} POST {url}): "
                f"{exc.read()[:400].decode(errors='replace')}"
            ) from exc
        except urllib.error.URLError as exc:
            raise AIProviderError(f"Could not reach fal.ai ({url}): {exc.reason}") from exc

    def get_json(self, url: str, headers: dict, timeout: float) -> dict:
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            raise AIProviderError(
                f"fal.ai request failed (HTTP {exc.code} GET {url}): "
                f"{exc.read()[:400].decode(errors='replace')}"
            ) from exc
        except urllib.error.URLError as exc:
            raise AIProviderError(f"Could not reach fal.ai ({url}): {exc.reason}") from exc

    def download(self, url: str, dest_path: Path, timeout: float) -> Path:
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                dest_path.write_bytes(resp.read())
        except urllib.error.HTTPError as exc:
            raise AIProviderError(
                f"Downloading the generated clip failed (HTTP {exc.code} {url})"
            ) from exc
        except urllib.error.URLError as exc:
            raise AIProviderError(f"Could not download the generated clip ({url}): {exc.reason}") from exc
        if not dest_path.exists() or dest_path.stat().st_size == 0:
            raise AIProviderError(f"fal.ai returned an empty video file ({url})")
        return dest_path


# ---------------------------------------------------------------------------
# fal.ai provider
# ---------------------------------------------------------------------------

class FalProvider:
    """fal.ai Wan 2.5 via the queue API (text-to-video + image-to-video).

    Constructing the provider validates the key and the resolution up
    front — a missing key raises AIProviderNotConfiguredError before any
    HTTP call is made, so the caller can fail fast with the exact setup
    step instead of burning LLM/TTS work first.
    """

    name = "fal"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        t2v_endpoint: str | None = None,
        i2v_endpoint: str | None = None,
        resolution: str | None = None,
        poll_timeout_s: float | None = None,
        poll_interval_s: float | None = None,
        transport=None,
    ):
        key = (api_key if api_key is not None else settings.fal_api_key or "").strip()
        if not key:
            raise AIProviderNotConfiguredError(FAL_KEY_HELP)
        self.api_key = key
        self.t2v_endpoint = t2v_endpoint or settings.fal_model or FAL_T2V_ENDPOINT_DEFAULT
        self.i2v_endpoint = i2v_endpoint or settings.fal_image_model or FAL_I2V_ENDPOINT_DEFAULT
        self.resolution = resolution or settings.fal_resolution or "480p"
        if self.resolution not in FAL_RATES_USD_PER_SECOND:
            raise ValueError(
                f"Unknown fal resolution {self.resolution!r} — known: "
                f"{sorted(FAL_RATES_USD_PER_SECOND)}"
            )
        self.poll_timeout_s = float(poll_timeout_s if poll_timeout_s is not None else settings.fal_poll_timeout_s)
        self.poll_interval_s = float(poll_interval_s if poll_interval_s is not None else settings.fal_poll_interval_s)
        self.transport = transport or _UrllibTransport()

    # -- queue API ---------------------------------------------------------

    def _headers(self) -> dict:
        return {"Authorization": f"Key {self.api_key}"}

    def _submit(self, endpoint: str, payload: dict) -> str:
        data = self.transport.post_json(
            f"{FAL_QUEUE_BASE}/{endpoint}", payload, self._headers(), timeout=120,
        )
        request_id = str(data.get("request_id") or "").strip()
        if not request_id:
            raise AIProviderError(f"fal.ai accepted the request but returned no request_id: {data!r}"[:300])
        return request_id

    def submit_text_to_video(self, prompt: str, *, duration_s: float = CLIP_SECONDS) -> str:
        if int(duration_s) not in (5, 10):
            raise ValueError("fal Wan 2.5 generates 5 or 10 seconds per clip")
        return self._submit(self.t2v_endpoint, {
            "prompt": prompt[:MAX_PROMPT_CHARS],
            "aspect_ratio": ASPECT_RATIO,
            "resolution": self.resolution,
            "duration": str(int(duration_s)),
        })

    def submit_image_to_video(self, image_data_uri: str, prompt: str, *, duration_s: float = CLIP_SECONDS) -> str:
        if int(duration_s) not in (5, 10):
            raise ValueError("fal Wan 2.5 generates 5 or 10 seconds per clip")
        if not (image_data_uri or "").startswith("data:image/"):
            raise ValueError("image-to-video needs the first frame as a data:image/... URI")
        return self._submit(self.i2v_endpoint, {
            "image_url": image_data_uri,
            "prompt": prompt[:MAX_PROMPT_CHARS],
            "aspect_ratio": ASPECT_RATIO,
            "resolution": self.resolution,
            "duration": str(int(duration_s)),
        })

    def wait_for_result(self, endpoint: str, request_id: str) -> dict:
        """Poll until COMPLETED and return the result payload (video URL).

        Raises AIProviderError when fal reports FAILED (with fal's logs
        when present) or when the poll times out — the caller must not
        treat a timed-out job as a video.
        """
        status_url = f"{FAL_QUEUE_BASE}/{endpoint}/requests/{request_id}/status"
        result_url = f"{FAL_QUEUE_BASE}/{endpoint}/requests/{request_id}"
        deadline = time.monotonic() + self.poll_timeout_s
        last_status: dict = {}
        while True:
            last_status = self.transport.get_json(status_url, self._headers(), timeout=60)
            status = str(last_status.get("status") or "").upper()
            if status == "COMPLETED":
                result = self.transport.get_json(result_url, self._headers(), timeout=120)
                video = (result.get("video") or {}) if isinstance(result, dict) else {}
                url = str(video.get("url") or "").strip()
                if not url:
                    raise AIProviderError(
                        f"fal.ai finished request {request_id} but returned no video URL: {result!r}"[:300]
                    )
                return {"video_url": url, "request_id": request_id, "seed": result.get("seed")}
            if status == "FAILED":
                logs = last_status.get("logs") or last_status.get("error") or ""
                raise AIProviderError(
                    f"fal.ai generation failed (request {request_id}): {logs}"[:500]
                )
            if time.monotonic() >= deadline:
                raise AIProviderError(
                    f"fal.ai generation timed out after {self.poll_timeout_s:g}s "
                    f"(request {request_id}, last status {status or 'unknown'}) — "
                    "no video was produced; the request may still be running on fal.ai"
                )
            time.sleep(self.poll_interval_s)

    def generate_clip(
        self, *, prompt: str, out_path: str | Path,
        duration_s: float = CLIP_SECONDS, image_data_uri: str | None = None,
    ) -> dict:
        """Generate one clip and download it to ``out_path``.

        Returns the clip record (path, video URL, request id, seconds,
        estimated cost). The cost is an estimate from fal's published
        rates — fal bills the key owner's account, not this code.
        """
        if image_data_uri:
            request_id = self.submit_image_to_video(image_data_uri, prompt, duration_s=duration_s)
            kind = "image-to-video"
        else:
            request_id = self.submit_text_to_video(prompt, duration_s=duration_s)
            kind = "text-to-video"
        endpoint = self.i2v_endpoint if image_data_uri else self.t2v_endpoint
        result = self.wait_for_result(endpoint, request_id)
        path = self.transport.download(result["video_url"], Path(out_path), timeout=600)
        return {
            "path": str(path),
            "video_url": result["video_url"],
            "request_id": request_id,
            "kind": kind,
            "seconds": float(duration_s),
            "estimated_cost_usd": estimate_cost_usd(duration_s, self.resolution),
        }


# ---------------------------------------------------------------------------
# Fake provider — test-only, no network, no cost
# ---------------------------------------------------------------------------

class FakeProvider:
    """In-memory/test-only engine: a short motion-art clip via FFmpeg.

    Same three-method contract as FalProvider (``generate_clip`` plus
    the ``name`` / endpoint / ``resolution`` attributes), but nothing
    leaves the box: each clip is a locally generated moving visual
    (``backend/video_pipeline/visuals.py`` scene art + Ken Burns)
    derived deterministically from the prompt. It used to be a solid
    colour — exactly the caption-only defect the visual QA gate now
    rejects — so even the fake engine must produce a real visual.
    Estimated cost is always $0.00. This is what proves the
    background-job flow end to end (enqueue -> Celery task -> chaining
    -> narration -> burn-in -> draft Post) without a key or a paid
    call. It must never be mistaken for a real generation — clip
    records carry ``provider="fake"`` and ``video_url=None``.
    """

    name = "fake"
    t2v_endpoint = "fake/text-to-video"
    i2v_endpoint = "fake/image-to-video"
    resolution = "480p"

    def __init__(self, *, ffmpeg: str = "ffmpeg"):
        self.ffmpeg = ffmpeg

    def generate_clip(
        self, *, prompt: str, out_path: str | Path,
        duration_s: float = CLIP_SECONDS, image_data_uri: str | None = None,
    ) -> dict:
        if int(duration_s) not in (5, 10):
            raise ValueError("fake provider generates 5 or 10 seconds per clip")
        return _local_motion_clip(
            prompt=prompt, out_path=out_path, duration_s=duration_s,
            image_data_uri=image_data_uri, ffmpeg=self.ffmpeg,
            request_prefix="fake",
        )


def _local_motion_clip(*, prompt: str, out_path: str | Path,
                       duration_s: float, image_data_uri: str | None,
                       ffmpeg: str, request_prefix: str) -> dict:
    """One silent moving visual from local scene art (visuals.py).

    The scene sentence is the prompt's ``THIS CLIP:`` beat when present
    (compose_generation_prompt), else the prompt tail; the motif and
    palette follow the beat text. Chained clips (image_data_uri given)
    still render fresh scene art per beat — the local engine has no
    image-to-video model, and a frozen chained frame would fail the
    motion/visual QA the finished video must pass.
    """
    from backend.video_pipeline.visuals import (
        VisualSupplyError,
        render_motion_clip,
        render_scene_art,
    )

    beat = (prompt or "").rsplit("THIS CLIP:", 1)[-1].strip() or (prompt or "")
    # Skill-bypass fix: this used to render with template_key=None,
    # discarding the template palette/motif along with the skill.
    what_if = _is_what_if_prompt(prompt, beat)
    template_key = "zack-d-style" if what_if else None
    fallback_reason = None
    if what_if:
        fallback_reason = (
            "gateway video/image and threejs code render did not supply "
            "this What-If beat; local-motion is the LAST fallback")
        logger.warning("ai_video local-motion LAST fallback for What-If "
                       "beat %r (%s)", beat[:80], fallback_reason)
    import hashlib

    seed = int(hashlib.sha256(beat.encode()).hexdigest()[:8], 16)
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    still = path.with_suffix(".scene.png")
    try:
        render_scene_art(topic=beat[:120], sentence=beat,
                         template_key=template_key,
                         scene_index=seed % 4, out_path=still)
        render_motion_clip(still, path, duration_s=float(duration_s),
                           variant=seed % 3, ffmpeg=ffmpeg)
    except VisualSupplyError as exc:
        raise AIProviderError(str(exc)) from exc
    return {
        "path": str(path),
        "video_url": None,
        "request_id": f"{request_prefix}-{uuid.uuid4().hex[:8]}",
        "kind": "image-to-video" if image_data_uri else "text-to-video",
        "seconds": float(duration_s),
        "estimated_cost_usd": 0.0,
        "visual_layer": True,
        "visual_source": "local_motion_art",
        "fallback_reason": fallback_reason,
    }


class LocalMotionProvider:
    """Free local visual engine — no key, no network, $0 (visuals.py).

    The honest free alternative when no AI-video key is configured:
    per-beat scene art (template palette + topic motif) with a Ken
    Burns move, silent, ready for narration + captions. It is NOT an
    AI video model and never claims to be — clip records carry
    ``visual_source="local_motion_art"``. Select it with
    ``AI_VIDEO_PROVIDER=local-motion``; the Muse gateway image path
    (visuals.build_visual_segments) remains the preferred free visual
    for the moneyprinter/Studio render.
    """

    name = "local-motion"
    t2v_endpoint = "local-motion/scene-art"
    i2v_endpoint = "local-motion/scene-art"
    resolution = "1080p"

    def __init__(self, *, ffmpeg: str = "ffmpeg"):
        self.ffmpeg = ffmpeg

    def generate_clip(
        self, *, prompt: str, out_path: str | Path,
        duration_s: float = CLIP_SECONDS, image_data_uri: str | None = None,
    ) -> dict:
        if not 1 <= float(duration_s) <= 15:
            raise ValueError("local-motion generates 1-15 seconds per clip")
        beat = (prompt or "").rsplit("THIS CLIP:", 1)[-1].strip() or (prompt or "")
        if _is_what_if_prompt(prompt, beat):
            # Per-beat router: simple/geometric/studio -> Three.js
            # code render (cheap); complicated/organic/photoreal ->
            # gateway video with the full skill prompt. Local motion
            # art only as the last fallback (logged in _local_motion_clip).
            from backend.video_pipeline.threejs import (
                build_scene_spec, route_beat)

            spec = build_scene_spec(topic=beat[:120], beat=beat,
                                    template_key="zack-d-style",
                                    scene_index=0,
                                    duration_s=min(5.0, float(duration_s)))
            decision = route_beat(topic=beat[:120], beat=beat, spec=spec,
                                  duration_s=duration_s)
            if decision["route"] == "gateway":
                clip = GatewayVideoProvider(ffmpeg=self.ffmpeg).generate_clip(
                    prompt=prompt, out_path=out_path, duration_s=duration_s,
                    image_data_uri=image_data_uri)
                clip["route_decision"] = decision
                return clip
            clip = _threejs_clip(prompt=prompt, beat=beat, out_path=out_path,
                                 duration_s=duration_s, ffmpeg=self.ffmpeg,
                                 request_prefix="local-motion-threejs")
            if clip is not None:
                clip["route_decision"] = decision
                return clip
        return _local_motion_clip(
            prompt=prompt, out_path=out_path, duration_s=duration_s,
            image_data_uri=image_data_uri, ffmpeg=self.ffmpeg,
            request_prefix="local-motion",
        )



def _is_what_if_prompt(prompt: str, beat: str) -> bool:
    """True when this clip is a What-If (zack-d-style) beat."""
    text = (prompt or "").lower()
    if "video template — what-if" in text or "zack-d" in text:
        return True
    low = (beat or "").strip().lower()
    return low.startswith(("what if", "what would happen if",
                           "what happens if"))


def _threejs_clip(*, prompt: str, beat: str, out_path: str | Path,
                  duration_s: float, ffmpeg: str,
                  request_prefix: str) -> dict | None:
    """One silent Three.js What-If clip, or None to fall back.

    The 3D code renderer (``threejs/``) holds the skill's fixed core
    — same man/woman, teal studio + one location, scale trick,
    in-place transformation — that local motion art cannot. Any
    failure returns None; the caller renders local motion art.
    """
    try:
        from backend.video_pipeline.threejs import (
            build_scene_spec, render_segments, threejs_enabled,
        )
        from backend.video_pipeline.visuals import CANVAS_H, CANVAS_W

        if not threejs_enabled():
            return None
        path = Path(out_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        spec = build_scene_spec(
            topic=beat[:120], beat=beat, template_key="zack-d-style",
            scene_index=0, duration_s=min(5.0, max(2.5, float(duration_s))))
        rendered = render_segments([spec], path.parent, canvas_w=CANVAS_W,
                                   canvas_h=CANVAS_H, ffmpeg=ffmpeg)
        result = rendered[0] if rendered else None
        if not result:
            return None
        if Path(result["path"]) != path:
            Path(result["path"]).replace(path)
        return {
            "path": str(path),
            "video_url": None,
            "request_id": f"{request_prefix}-{uuid.uuid4().hex[:8]}",
            "kind": "text-to-video",
            "seconds": float(spec["duration_s"]),
            "estimated_cost_usd": 0.0,
            "visual_layer": True,
            "visual_source": "threejs_code_render",
            "scene_spec": spec,
            "cache_hit": bool(result.get("cache_hit")),
        }
    except Exception:  # noqa: BLE001 - caller falls back to local art
        return None


class ThreeJSProvider:
    """Free 3D code-render engine for What-If beats — $0, no network.

    Select with ``AI_VIDEO_PROVIDER=threejs``. Renders the zack-d
    skill core with vendored Three.js in headless Chromium
    (``threejs/``); if Chromium/WebGL is unavailable it falls back to
    local motion art and says so in ``visual_source`` — never blank,
    never claimed as AI footage.
    """

    name = "threejs"
    t2v_endpoint = "threejs/what-if-3d"
    i2v_endpoint = "threejs/what-if-3d"
    resolution = "1080p"

    def __init__(self, *, ffmpeg: str = "ffmpeg"):
        self.ffmpeg = ffmpeg

    def generate_clip(
        self, *, prompt: str, out_path: str | Path,
        duration_s: float = CLIP_SECONDS, image_data_uri: str | None = None,
    ) -> dict:
        if not 1 <= float(duration_s) <= 15:
            raise ValueError("threejs generates 1-15 seconds per clip")
        beat = (prompt or "").rsplit("THIS CLIP:", 1)[-1].strip() or (prompt or "")
        clip = _threejs_clip(prompt=prompt, beat=beat, out_path=out_path,
                             duration_s=duration_s, ffmpeg=self.ffmpeg,
                             request_prefix="threejs")
        if clip is not None:
            return clip
        return _local_motion_clip(
            prompt=prompt, out_path=out_path, duration_s=duration_s,
            image_data_uri=image_data_uri, ffmpeg=self.ffmpeg,
            request_prefix="threejs-fallback",
        )



class GatewayVideoProvider:
    """Muse gateway ``kind="video"`` engine — full skill per beat.

    Skill-bypass fix (user correction, 2026-12-20): there was no
    gateway-video provider at all, so a What-If beat could only go
    to fal (skill truncated to its 1500-char cap) or local-motion
    (skill discarded, ``template_key=None``) — the Sofia bypass.
    This provider sends the template's FULL prompt_block plus the
    beat and stamps ``template_key`` into the gateway params so
    gateway skill-injection resolves the What-If skill, not a
    generic video-family skill. Any gateway failure falls to the
    Three.js code render, then local motion art as the LAST
    fallback with a logged reason — never blank, never silent.

    Select with ``AI_VIDEO_PROVIDER=gateway``. ``gateway_client``
    is injectable for prompt-capture tests:
    ``gateway_client(prompt, params, out_path) -> Path | None``.
    """

    name = "gateway"
    t2v_endpoint = "muse-gateway/video"
    i2v_endpoint = "muse-gateway/video"
    resolution = "1080p"

    def __init__(self, *, ffmpeg: str = "ffmpeg", user_id: int | None = None,
                 gateway_client=None, timeout_s: float | None = None):
        self.ffmpeg = ffmpeg
        self.user_id = user_id
        self.gateway_client = gateway_client
        self.timeout_s = timeout_s

    def _full_skill_prompt(self, prompt: str, beat: str) -> str:
        if not _is_what_if_prompt(prompt, beat):
            return prompt
        from backend.video_pipeline.video_templates import get_video_template

        block = get_video_template("zack-d-style").prompt_block
        if block in (prompt or ""):
            return prompt
        return block + (f"\nTHIS CLIP: {beat}" if beat else "")

    def _fetch_gateway_video(self, prompt: str, params: dict,
                             out_path: Path) -> Path | None:
        if self.gateway_client is not None:
            got = self.gateway_client(prompt, params, out_path)
            return Path(got) if got and Path(got).is_file() else None
        from backend.db.session import SessionLocal
        from backend.gateway import service as gateway

        db = SessionLocal()
        try:
            row = gateway.enqueue(db, kind="video",
                                  prompt={"prompt": prompt}, params=params,
                                  user_id=self.user_id)
            done = gateway.wait_for_result(db, request_id=row.id,
                                           timeout_s=self.timeout_s)
        finally:
            db.close()
        media_url = (getattr(done, "media_url", None) or "").strip()
        if not media_url:
            return None
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if media_url.startswith("/media-files/"):
            from backend.media_engine.storage import get_media_storage

            got = get_media_storage().get_bytes(
                key=media_url[len("/media-files/"):])
            if not got:
                return None
            out_path.write_bytes(got[0])
        elif media_url.startswith(("https://", "http://")):
            from backend.security.http import safe_get
            resp = safe_get(media_url, max_bytes=64 * 1024 * 1024,
                            timeout=180)
            if resp.status_code >= 400:
                return None
            data = resp.content
            if len(data) > 64 * 1024 * 1024:
                return None
            out_path.write_bytes(data)
        else:
            return None
        return out_path if out_path.stat().st_size > 0 else None

    def generate_clip(
        self, *, prompt: str, out_path: str | Path,
        duration_s: float = CLIP_SECONDS, image_data_uri: str | None = None,
    ) -> dict:
        if not 1 <= float(duration_s) <= 15:
            raise ValueError("gateway generates 1-15 seconds per clip")
        beat = (prompt or "").rsplit("THIS CLIP:", 1)[-1].strip() or (prompt or "")
        what_if = _is_what_if_prompt(prompt, beat)
        full_prompt = self._full_skill_prompt(prompt, beat)
        params = {"aspect_ratio": ASPECT_RATIO,
                  "purpose": "video_scene_visual",
                  "duration_s": float(duration_s)}
        if what_if:
            params["template_key"] = "zack-d-style"
        path = Path(out_path)
        try:
            got = self._fetch_gateway_video(full_prompt, params, path)
        except Exception as exc:  # noqa: BLE001 - fall to threejs/local
            logger.warning("gateway video unavailable (%s); trying "
                           "threejs code render, then local-motion LAST "
                           "fallback", exc)
            got = None
        if got is not None:
            return {
                "path": str(got), "video_url": None,
                "request_id": f"gateway-{uuid.uuid4().hex[:8]}",
                "kind": "text-to-video", "seconds": float(duration_s),
                "estimated_cost_usd": 0.0, "visual_layer": True,
                "visual_source": "muse_gateway_video",
                "skill_prompt_chars": len(full_prompt),
            }
        logger.warning("gateway video supplied no clip for beat %r; "
                       "trying threejs code render", beat[:80])
        if what_if:
            clip = _threejs_clip(prompt=full_prompt, beat=beat,
                                 out_path=out_path, duration_s=duration_s,
                                 ffmpeg=self.ffmpeg,
                                 request_prefix="gateway-threejs")
            if clip is not None:
                return clip
        return _local_motion_clip(
            prompt=full_prompt, out_path=out_path, duration_s=duration_s,
            image_data_uri=image_data_uri, ffmpeg=self.ffmpeg,
            request_prefix="gateway-fallback")



class AutoProvider(LocalMotionProvider):
    """Router engine: per-beat Three.js vs gateway-video decision.

    Select with ``AI_VIDEO_PROVIDER=auto``. What-If beats are routed
    by complexity (``threejs/router.py``, decision logged with
    reason + cost/token estimate); other beats use local motion art.
    Local motion art is the last fallback, never a routed choice
    for What-If.
    """

    name = "auto"
    t2v_endpoint = "auto/router"
    i2v_endpoint = "auto/router"


# ---------------------------------------------------------------------------
# Provider registry — the engine choice (AI_VIDEO_PROVIDER, default "fal")
# ---------------------------------------------------------------------------

#: name -> zero-arg factory. ``fal`` is the first real engine; ``fake``
#: is the test-only engine. New engines register here (see
#: docs/VIDEO-ENGINES.md) — nothing else in the codebase names an
#: engine directly.
_PROVIDER_FACTORIES: dict[str, object] = {
    "fal": FalProvider,
    "fake": FakeProvider,
    "local-motion": LocalMotionProvider,
    "threejs": ThreeJSProvider,
    "gateway": GatewayVideoProvider,
    "muse-gateway": GatewayVideoProvider,
    "auto": AutoProvider,
}


def register_provider(name: str, factory) -> None:
    """Register a new video engine under ``name``.

    ``factory`` is a zero-arg callable returning a provider object
    implementing the engine contract (``generate_clip`` + ``name`` /
    ``t2v_endpoint`` / ``i2v_endpoint`` / ``resolution``). Registering
    an existing name replaces it — tests use this to stub an engine
    and must restore the original afterwards.
    """
    key = (name or "").strip().lower()
    if not key:
        raise ValueError("register_provider needs a non-empty provider name")
    if not callable(factory):
        raise ValueError(f"register_provider({name!r}) needs a callable factory")
    _PROVIDER_FACTORIES[key] = factory


def list_providers() -> list[str]:
    """Names of the registered video engines, in registration order."""
    return list(_PROVIDER_FACTORIES)


def get_provider(name: str | None = None):
    """Return the configured video engine.

    ``name`` wins when given; otherwise the ``AI_VIDEO_PROVIDER``
    setting (default ``"fal"``). An unknown name raises ValueError
    naming the known engines — never a silent fallback. A real engine
    with a missing key raises its own ``AIProviderNotConfiguredError``
    from its constructor, before any HTTP call or paid generation.
    """
    key = (name or "").strip().lower() or (settings.ai_video_provider or "fal").strip().lower()
    factory = _PROVIDER_FACTORIES.get(key)
    if factory is None:
        raise ValueError(
            f"Unknown AI video provider {key!r} — known providers: "
            f"{sorted(_PROVIDER_FACTORIES)} (set AI_VIDEO_PROVIDER to one "
            "of them, or register a new engine — see docs/VIDEO-ENGINES.md)"
        )
    return factory()


# ---------------------------------------------------------------------------
# Chaining: beats -> clips -> one video
# ---------------------------------------------------------------------------

def extract_last_frame(video_path: str | Path, out_jpg: str | Path, *, ffmpeg: str = "ffmpeg") -> Path:
    """Extract the last frame of a clip as a JPEG (first frame of the next)."""
    out = Path(out_jpg)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y", "-sseof", "-0.1", "-i", str(video_path),
           "-frames:v", "1", str(out)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise AIProviderError(
            f"Could not extract the last frame of {video_path} for chaining "
            f"(ffmpeg exit {result.returncode}): {result.stderr.strip()[-500:]}"
        )
    return out


def _frame_data_uri(jpg_path: str | Path) -> str:
    data = Path(jpg_path).read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def concat_clips(
    clip_paths: list[str | Path], out_path: str | Path,
    *, total_seconds: float | None = None, ffmpeg: str = "ffmpeg",
) -> Path:
    """Concatenate generated clips into one canvas-size video.

    Clips are re-encoded to the house canvas (720x1280 on small
    hosts, else 1080x1920; padded) so a 480p fal clip and the local
    pipeline share one frame size. Forcing 1080x1920 on the 512MB
    free tier OOM-killed the web process mid-render (live proof
    2026-12-20, job 4 died twice at ~6-8 min with 502s).
    ``total_seconds`` trims the tail (the narration length).
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    concat_list = out.parent / f"{out.stem}-concat.txt"
    concat_list.write_text("".join(
        f"file '{Path(p).resolve()}'\n" for p in clip_paths
    ), encoding="utf-8")
    from backend.video_pipeline.visuals import CANVAS_H, CANVAS_W

    vf = (f"scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=decrease,"
          f"pad={CANVAS_W}:{CANVAS_H}:(ow-iw)/2:(oh-ih)/2,fps=24")
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
           "-vf", vf, "-filter_threads", "1",
           "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if total_seconds is not None:
        cmd += ["-t", f"{float(total_seconds):.2f}"]
    cmd.append(str(out))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise AIProviderError(
            f"ffmpeg failed concatenating {len(clip_paths)} clips "
            f"(exit {result.returncode}): {result.stderr.strip()[-800:]}"
        )
    return out


def mux_narration(video_path: str | Path, audio_path: str | Path,
                  out_path: str | Path, *, ffmpeg: str = "ffmpeg") -> Path:
    """Mix the Kokoro narration over a silent generated video.

    ``-shortest`` trims the audio when the narration runs past the
    video (a single over-long beat); the overrun is recorded in the
    clip plan, never hidden.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y", "-i", str(video_path), "-i", str(audio_path),
           "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
           "-shortest", str(out)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise AIProviderError(
            f"ffmpeg failed mixing narration into {video_path} "
            f"(exit {result.returncode}): {result.stderr.strip()[-800:]}"
        )
    return out


def generate_chained_video(
    provider, *, template, clips: list[dict],
    out_dir: str | Path, job_id: str,
) -> dict:
    """Generate one clip per planned beat and concatenate them.

    ``provider`` is any registered engine (see ``get_provider``) —
    clip 1 is text-to-video; every later clip is image-to-video from
    the previous clip's last frame, so the scene holds together across
    the chain. Returns the clip records, the concatenated path, the
    total seconds and the estimated cost (the engine's own rates; the
    fake engine reports $0.00).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not clips:
        raise ValueError("generate_chained_video needs at least one planned clip")
    provider_name = getattr(provider, "name", "fal")
    made: list[dict] = []
    prev_path: Path | None = None
    for i, clip in enumerate(clips):
        # Full prompt_block per beat for every provider except fal
        # (whose API cap forces truncation, logged in compose).
        prompt = compose_generation_prompt(
            template, clip["text"],
            max_chars=MAX_PROMPT_CHARS if provider_name == "fal" else None)
        clip_path = out_dir / f"gen-clip-{i + 1}.mp4"
        if i == 0 or prev_path is None:
            record = provider.generate_clip(prompt=prompt, out_path=clip_path)
        else:
            frame_path = extract_last_frame(prev_path, out_dir / f"gen-frame-{i}.jpg")
            record = provider.generate_clip(
                prompt=prompt, out_path=clip_path,
                image_data_uri=_frame_data_uri(frame_path),
            )
        record["clip_index"] = i + 1
        record["beats"] = clip["beats"]
        record["spoken_seconds"] = clip["spoken_seconds"]
        record["overrun_seconds"] = clip.get("overrun_seconds", 0.0)
        made.append(record)
        prev_path = Path(record["path"])
    total_seconds = round(sum(c["clip_seconds"] for c in clips), 2)
    combined = concat_clips(
        [c["path"] for c in made], out_dir / "combined.mp4",
        total_seconds=total_seconds,
    )
    # Visual QA gate: a provider returning flat colour/black (the
    # caption-only defect) fails here, before narration/captions are
    # spent on it and long before anything can publish it.
    from backend.video_pipeline.visuals import (
        analyze_video_visuals,
        measured_caption_only,
    )

    visual_qa = analyze_video_visuals(combined)
    if measured_caption_only(visual_qa):
        raise AIProviderError(
            "Generated video has no visual layer (caption-only/blank) — "
            "refusing to finish or publish it. "
            + "; ".join(visual_qa["reasons"]))
    total_cost = round(sum(c["estimated_cost_usd"] for c in made), 4)
    return {
        "ok": True,
        "job_id": job_id,
        "provider": provider_name,
        "model": getattr(provider, "t2v_endpoint", None),
        "image_model": getattr(provider, "i2v_endpoint", None),
        "resolution": getattr(provider, "resolution", None),
        "clips": made,
        "clip_count": len(made),
        "video_path": str(combined),
        "total_seconds": total_seconds,
        "estimated_cost_usd": total_cost,
        "visual_layer": bool(visual_qa.get("passed")),
        "visual_qa": visual_qa,
    }
