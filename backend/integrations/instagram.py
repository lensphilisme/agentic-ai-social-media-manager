"""Instagram publishing for the professional account linked to a Page.

Facebook Login discovery already stores ``Page.instagram_id`` and the
OAuth scopes already include ``instagram_content_publish`` — this module
is the missing publish half. One Facebook feed post cross-posts to the
linked Instagram account in the same action (see ``backend/publishing.py``)
instead of the user posting twice.

Graph API shape (Instagram Content Publishing):
  POST /{ig-id}/media          -> container id (image_url / video_url,
                                  media_type=REELS|STORIES|CAROUSEL,
                                  is_carousel_item for carousel children)
  GET  /{container-id}?fields=status_code   (poll until FINISHED)
  POST /{ig-id}/media_publish  {creation_id} -> published media id

Media URL problem: Instagram fetches media from a public URL; it cannot
read our private ``/media-files/...`` store, and it only accepts JPEG
images (our templates render PNG). So images — local or public — are
first uploaded to the Facebook Page as unpublished photos and the
resulting CDN ``images[].source`` URL (public, JPEG) is handed to
Instagram. Local videos use a short-lived signed public URL
(``backend/security/signed_media.py``) and fail with a clear, recorded
error when neither ``PUBLIC_BASE_URL`` nor ``RENDER_EXTERNAL_URL`` is available.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import requests

from config.settings import settings
from backend.integrations.facebook.results import FacebookAPIError, decode_result, require_object_id
from backend.models.page import Page
from backend.security.crypto import decrypt_token

CAPTION_LIMIT = 2200
_VIDEO_EXTS = {".mp4", ".mov"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


class InstagramPublishError(RuntimeError):
    """Cross-post failed in a way the user can act on; message is shown."""


def _graph_base() -> str:
    version = (settings.facebook_graph_api_version or "v23.0").strip()
    if not version.startswith("v"):
        version = f"v{version}"
    return f"https://graph.facebook.com/{version}"


def _is_video_url(url: str) -> bool:
    return Path(urlsplit(url).path).suffix.lower() in _VIDEO_EXTS


def _is_image_url(url: str) -> bool:
    return Path(urlsplit(url).path).suffix.lower() in _IMAGE_EXTS


class InstagramClient:
    """Publish to one Page's linked Instagram account.

    ``http_post``/``http_get``/``sleep`` are injectable so tests mock the
    Graph API without network; production uses ``requests``.
    """

    def __init__(
        self,
        page: Page,
        *,
        http_post: Callable[..., Any] | None = None,
        http_get: Callable[..., Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        poll_attempts: int = 30,
        poll_interval_s: float = 2.0,
    ) -> None:
        if not getattr(page, "instagram_id", None):
            raise InstagramPublishError("No Instagram account is linked to this Page")
        self._page = page
        self._ig_id = str(page.instagram_id)
        self._token = decrypt_token(page.access_token)
        self._post = http_post or requests.post
        self._get = http_get or requests.get
        self._sleep = sleep
        self._poll_attempts = max(1, poll_attempts)
        self._poll_interval_s = poll_interval_s

    # -- Graph plumbing ----------------------------------------------------
    def _graph_post(self, path: str, data: dict) -> dict:
        try:
            resp = self._post(
                f"{_graph_base()}/{path}",
                data={**data, "access_token": self._token},
                timeout=90, allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise InstagramPublishError(
                "Could not reach Instagram to cross-post — check the connection and retry"
            ) from exc
        if resp.status_code >= 500:
            raise InstagramPublishError("Instagram did not confirm the cross-post (server error)")
        try:
            value = decode_result(resp.json())
        except FacebookAPIError:
            raise InstagramPublishError(
                "Instagram rejected the cross-post — reconnect the Page so the "
                "Instagram publishing permission is granted, then retry"
            ) from None
        except ValueError:
            raise InstagramPublishError("Instagram returned an unreadable response") from None
        if resp.status_code >= 300:
            raise InstagramPublishError("Instagram rejected the cross-post")
        return value

    def _wait_finished(self, container_id: str) -> None:
        last_http_error = None
        status_detail = ""
        for attempt in range(self._poll_attempts):
            try:
                resp = self._get(
                    f"{_graph_base()}/{container_id}",
                    params={"fields": "status_code,status", "access_token": self._token},
                    timeout=30, allow_redirects=False,
                )
            except requests.RequestException:
                resp = None
            if resp is not None and resp.status_code >= 400:
                # HTTP errors are not "still processing": a 4xx (bad/expired
                # container, lost permission) will never become FINISHED, so
                # fail now with an actionable message instead of polling to
                # a misleading timeout. 5xx may be transient — keep polling
                # but remember it for the final error.
                if resp.status_code < 500:
                    raise InstagramPublishError(
                        "Instagram rejected the media status check "
                        f"(HTTP {resp.status_code}) — reconnect the Page so the "
                        "Instagram publishing permission is granted, then retry"
                    )
                last_http_error = resp.status_code
                status = ""
            else:
                try:
                    body = (resp.json() or {}) if resp is not None else {}
                except ValueError:
                    body = {}
                if isinstance(body, dict) and body.get("error"):
                    raise InstagramPublishError(
                        "Instagram rejected the media status check — reconnect "
                        "the Page so the Instagram publishing permission is "
                        "granted, then retry"
                    )
                status = str(body.get("status_code") or "") if isinstance(body, dict) else ""
                status_detail = str(body.get("status") or "") if isinstance(body, dict) else ""
            if status == "FINISHED":
                return
            if status in {"ERROR", "EXPIRED"}:
                raise InstagramPublishError(
                    "Instagram could not process the media (unsupported format or size)"
                    + (f": {status_detail}" if status_detail else "")
                )
            if attempt + 1 < self._poll_attempts:
                self._sleep(self._poll_interval_s)
        if last_http_error:
            raise InstagramPublishError(
                f"Instagram media processing could not be confirmed (HTTP {last_http_error}) "
                "— check Instagram before retrying"
            )
        raise InstagramPublishError("Instagram media processing timed out — nothing was published there")

    def _publish_container(self, container_id: str) -> str:
        self._wait_finished(container_id)
        result = self._graph_post(f"{self._ig_id}/media_publish", {"creation_id": container_id})
        return require_object_id(result)

    # -- Media URL preparation ---------------------------------------------
    def _public_image_url(self, url: str) -> str:
        """A public JPEG URL Instagram can fetch, via an unpublished
        Facebook Page photo (also converts our PNG templates to JPEG)."""
        from backend.integrations.facebook.service import _is_local_media_url

        data: dict[str, Any] = {"published": "false"}
        files = None
        if _is_local_media_url(url):
            from backend.db.session import SessionLocal
            from backend.security.media import check_media_owner, private_key, read_media

            with SessionLocal() as db:
                check_media_owner(db, private_key(url), self._page.user_id)
            image_bytes, mime = read_media(private_key(url))
            files = {"source": ("image", image_bytes, mime)}
        elif urlsplit(url).scheme in {"http", "https"}:
            data["url"] = url
        else:
            raise InstagramPublishError(f"Media URL cannot be cross-posted to Instagram: {url[:120]}")

        try:
            resp = self._post(
                f"{_graph_base()}/{self._page.page_id}/photos",
                data={**data, "access_token": self._token},
                files=files, timeout=90, allow_redirects=False,
            )
            photo_id = require_object_id(decode_result(resp.json()))
            meta = self._get(
                f"{_graph_base()}/{photo_id}",
                params={"fields": "images", "access_token": self._token},
                timeout=30, allow_redirects=False,
            )
            images = (meta.json() or {}).get("images") or []
            source = images[0].get("source") if images and isinstance(images[0], dict) else None
        except InstagramPublishError:
            raise
        except Exception:
            source = None
        if source:
            return str(source)
        if urlsplit(url).scheme == "https":
            # Direct public URL as a fallback (JPEGs work as-is).
            return url
        raise InstagramPublishError(
            "Could not prepare the image for Instagram — the Page photo upload "
            "did not return a public image URL"
        )

    def _public_video_url(self, url: str) -> str:
        from backend.integrations.facebook.service import _is_local_media_url

        if urlsplit(url).scheme in {"http", "https"} and not _is_local_media_url(url):
            return url
        if _is_local_media_url(url):
            # Preferred: unpublished Facebook Page video -> its CDN
            # source URL. Instagram's fetcher rejects our signed
            # backend URL in production (error 2207076, media download
            # failed) even though it serves fine to browsers; Meta's
            # own CDN is always fetchable by Instagram. Signed URL is
            # the fallback.
            try:
                from backend.db.session import SessionLocal
                from backend.security.media import check_media_owner, private_key, read_media

                with SessionLocal() as db:
                    check_media_owner(db, private_key(url), self._page.user_id)
                video_bytes, mime = read_media(private_key(url))
                resp = self._post(
                    f"{_graph_base()}/{self._page.page_id}/videos",
                    data={"published": "false", "access_token": self._token},
                    files={"source": ("video.mp4", video_bytes, mime or "video/mp4")},
                    timeout=180, allow_redirects=False,
                )
                video_id = require_object_id(decode_result(resp.json()))
                # The source URL exists before transcoding finishes;
                # handing Instagram a not-yet-processed video gets
                # container ERROR 2207076 (media download failed).
                # Poll until the FB video reports ready, then take
                # its CDN source.
                source = None
                for _attempt in range(30):
                    meta = self._get(
                        f"{_graph_base()}/{video_id}",
                        params={"fields": "source,status",
                                "access_token": self._token},
                        timeout=30, allow_redirects=False,
                    )
                    body = meta.json() or {}
                    source = body.get("source")
                    status = body.get("status") or {}
                    video_status = (status.get("video_status")
                                    if isinstance(status, dict) else None)
                    if source and video_status in (None, "ready"):
                        break
                    if video_status == "error":
                        raise InstagramPublishError(
                            "Facebook could not process the video for Instagram")
                    source = None
                    self._sleep(2.0)
                if source:
                    return str(source)
                raise InstagramPublishError(
                    "unpublished FB video not ready / no source URL")
            except Exception as exc:
                import logging

                logging.getLogger(__name__).warning(
                    "IG video: unpublished FB upload path failed (%s); "
                    "falling back to signed URL", exc)
            from backend.security.signed_media import signed_media_url

            signed = signed_media_url(url)
            if signed:
                # Pre-warm + verify exactly as Meta's fetcher will:
                # a Range probe wakes a spun-down free-tier backend
                # (cold start alone can exceed Meta's fetch timeout
                # -> 2207076) and proves 206/content-type before the
                # container is created. Log host+status, never the sig.
                import logging as _logging
                _log = _logging.getLogger(__name__)
                try:
                    probe = requests.get(
                        signed, headers={"Range": "bytes=0-1023"},
                        timeout=90, allow_redirects=False)
                    _log.warning(
                        "IG video signed-URL probe host=%s status=%s "
                        "content-type=%s content-range=%s",
                        urlsplit(signed).netloc, probe.status_code,
                        probe.headers.get("content-type"),
                        probe.headers.get("content-range"))
                    if probe.status_code not in (200, 206):
                        raise InstagramPublishError(
                            "Signed media URL probe failed "
                            f"(HTTP {probe.status_code}) — Instagram "
                            "cannot download this video yet; retry")
                except InstagramPublishError:
                    raise
                except Exception as exc:
                    _log.warning("IG video signed-URL probe error: %s", exc)
                return signed
            raise InstagramPublishError(
                "Instagram cannot fetch this video yet: set PUBLIC_BASE_URL to the "
                "backend's public URL (on Render: https://agentic-ai-backend-nffo.onrender.com) "
                "so a signed media link can be shared"
            )
        raise InstagramPublishError(f"Media URL cannot be cross-posted to Instagram: {url[:120]}")

    def _publish_video_resumable(self, url: str, *, media_type: str,
                                 caption: str = "") -> str:
        """Direct resumable upload for local videos (Meta rupload).

        URL-fetch containers keep failing in production with 2207076
        even when the signed/FB-CDN URL serves fine to browsers, so
        local bytes go straight to Meta: init a resumable container,
        POST the bytes to the returned uri, then poll/publish as usual.
        Raises InstagramPublishError on any init/upload failure so the
        caller can fall back to the URL path; a publish-stage failure
        is NOT raised as fallback-eligible (marked via attribute).
        """
        from backend.db.session import SessionLocal
        from backend.security.media import check_media_owner, private_key, read_media

        with SessionLocal() as db:
            check_media_owner(db, private_key(url), self._page.user_id)
        video_bytes, _mime = read_media(private_key(url))
        if not video_bytes:
            raise InstagramPublishError("Video file is empty — re-upload, then retry")
        data: dict[str, Any] = {"media_type": media_type,
                                "upload_type": "resumable"}
        if caption:
            data["caption"] = caption
        if media_type == "REELS":
            data["share_to_feed"] = "true"
        container = self._graph_post(f"{self._ig_id}/media", data)
        container_id = require_object_id(container)
        uri = container.get("uri") if isinstance(container, dict) else None
        if not uri:
            raise InstagramPublishError(
                "Instagram resumable upload did not return an upload URI")
        try:
            resp = self._post(
                str(uri), data=video_bytes,
                headers={"Authorization": f"OAuth {self._token}",
                         "offset": "0",
                         "file_size": str(len(video_bytes))},
                timeout=300, allow_redirects=False)
        except requests.RequestException as exc:
            raise InstagramPublishError(
                "Instagram resumable upload could not be reached — retry") from exc
        if resp.status_code >= 300:
            raise InstagramPublishError(
                f"Instagram resumable upload rejected the video (HTTP {resp.status_code})")
        try:
            return self._publish_container(container_id)
        except InstagramPublishError as exc:
            exc.publish_stage = True  # type: ignore[attr-defined]
            raise

    def _publish_local_video(self, url: str, *, media_type: str,
                             caption: str = "") -> str:
        """Resumable first for local videos; URL-fetch fallback only
        when init/upload failed (never after a publish attempt)."""
        from backend.integrations.facebook.service import _is_local_media_url

        if _is_local_media_url(url):
            try:
                return self._publish_video_resumable(
                    url, media_type=media_type, caption=caption)
            except InstagramPublishError as exc:
                if getattr(exc, "publish_stage", False):
                    raise
                import logging
                logging.getLogger(__name__).warning(
                    "IG resumable upload failed (%s); falling back to URL fetch", exc)
        data: dict[str, Any] = {"media_type": media_type,
                                "video_url": self._public_video_url(url)}
        if caption:
            data["caption"] = caption
        if media_type == "REELS":
            data["share_to_feed"] = "true"
        container = self._graph_post(f"{self._ig_id}/media", data)
        return self._publish_container(require_object_id(container))

    # -- Publishing ---------------------------------------------------------
    def publish_feed(self, *, media_urls: list[str], caption: str) -> dict:
        """One Instagram feed post: image, carousel, or reel."""
        urls = [u for u in (media_urls or []) if u]
        if not urls:
            raise InstagramPublishError("Instagram posts need an image or video — none was attached")
        caption = (caption or "").strip()
        caption_truncated = len(caption) > CAPTION_LIMIT
        if caption_truncated:
            caption = caption[: CAPTION_LIMIT - 1].rstrip() + "…"

        if len(urls) == 1 and _is_video_url(urls[0]):
            media_id = self._publish_local_video(
                urls[0], media_type="REELS", caption=caption)
            return {"id": media_id, "kind": "reel", "caption_truncated": caption_truncated}

        images = [u for u in urls if _is_image_url(u) or not _is_video_url(u)]
        if len(images) == 1:
            container = self._graph_post(f"{self._ig_id}/media", {
                "image_url": self._public_image_url(images[0]),
                "caption": caption,
            })
            return {"id": self._publish_container(require_object_id(container)), "kind": "image", "caption_truncated": caption_truncated}

        if not 2 <= len(images) <= 10:
            raise InstagramPublishError("An Instagram carousel needs 2 to 10 images")
        child_ids = []
        for image in images:
            child = self._graph_post(f"{self._ig_id}/media", {
                "image_url": self._public_image_url(image),
                "is_carousel_item": "true",
            })
            child_ids.append(require_object_id(child))
        container = self._graph_post(f"{self._ig_id}/media", {
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "caption": caption,
        })
        return {"id": self._publish_container(require_object_id(container)), "kind": "carousel", "caption_truncated": caption_truncated}

    def publish_story(self, *, image_url: str) -> dict:
        if not image_url:
            raise InstagramPublishError("Instagram Stories need an image — none was attached")
        if _is_video_url(image_url):
            media_id = self._publish_local_video(image_url, media_type="STORIES")
            return {"id": media_id, "kind": "story"}
        data = {"media_type": "STORIES", "image_url": self._public_image_url(image_url)}
        container = self._graph_post(f"{self._ig_id}/media", data)
        return {"id": self._publish_container(require_object_id(container)), "kind": "story"}
