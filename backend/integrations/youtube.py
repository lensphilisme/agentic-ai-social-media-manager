"""YouTube uploads via the OFFICIAL YouTube Data API v3.

Source: vendor/google-api-python-client (Apache-2.0). This is the supported
path — do not use unofficial uploaders. Needs a Google Cloud OAuth client:
set YOUTUBE_CREDENTIALS_FILE to a client-secrets JSON; the first run performs
the OAuth flow and stores tokens beside it (see Google's installed-app flow).
Daily upload quota is limited (a videos.insert costs ~1600 of 10,000 units),
so Shorts uploads are budgeted, not unlimited.
"""
from __future__ import annotations

from pathlib import Path

from config.settings import settings


def _credentials():
    if not settings.youtube_credentials_file:
        raise RuntimeError(
            "YouTube is not configured: set YOUTUBE_CREDENTIALS_FILE to an "
            "OAuth client-secrets JSON from Google Cloud (YouTube Data API v3)."
        )
    path = Path(settings.youtube_credentials_file)
    if not path.exists():
        raise RuntimeError(f"YouTube credentials file not found: {path}")
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError(
            "google-api-python-client / google-auth-oauthlib is not installed "
            "(pip install google-api-python-client google-auth-oauthlib)"
        ) from exc
    token_path = path.with_suffix(".token.json")
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(
            str(token_path), ["https://www.googleapis.com/auth/youtube.upload"]
        )
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(path), ["https://www.googleapis.com/auth/youtube.upload"]
            )
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json())
    return creds


def upload_video(
    video_path: str,
    *,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    category_id: str = "22",
    privacy: str = "private",
) -> dict:
    """Upload a video (Shorts get auto-detected by vertical + <=60s). Returns video id + URL.

    Privacy defaults to "private" — nothing goes public by accident. The
    caller (orchestrator/publisher) must explicitly set privacy="public".
    """
    # Wave 116: admin-supplied path, but still confined to the media
    # root — never an arbitrary server file uploaded off-box.
    from backend.captions.burn import validate_media_path
    try:
        path = validate_media_path(video_path)
    except ValueError:
        raise RuntimeError(
            "Video file must be generated media in the media library") from None
    if not path.exists():
        raise RuntimeError(f"Video file not found: {video_path}")
    if not title or len(title) > 100:
        raise RuntimeError("YouTube title must be 1-100 characters")
    if privacy not in {"private", "unlisted", "public"}:
        raise RuntimeError("privacy must be private, unlisted or public")
    creds = _credentials()
    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from googleapiclient.errors import HttpError
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError(
            "google-api-python-client is not installed "
            "(pip install google-api-python-client)"
        ) from exc
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": description or "",
            "tags": tags or [],
            "categoryId": category_id,
        },
        "status": {"privacyStatus": privacy},
    }
    media = MediaFileUpload(str(path), chunksize=1024 * 1024, resumable=True)
    try:
        request = youtube.videos().insert(
            part="snippet,status", body=body, media_body=media
        )
        response = None
        while response is None:
            _, response = request.next_chunk()
    except HttpError as exc:
        raise RuntimeError(f"YouTube upload failed: {exc}") from exc
    video_id = response.get("id")
    return {
        "ok": True,
        "platform": "youtube",
        "post_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
    }
