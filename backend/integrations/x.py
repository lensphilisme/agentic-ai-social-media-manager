"""X (Twitter) publishing via Tweepy — DISABLED until configured.

Source: vendor/tweepy (MIT). Needs an X developer app + OAuth 1.0a user
tokens (X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_TOKEN_SECRET).
Posting via the X API historically needs a paid tier (Basic or higher) —
confirm current pricing before promising free X posting. Rate limits are
tight for automation; this wrapper posts one tweet/thread at a time and
returns the platform post id, or raises a clear error.
"""
from __future__ import annotations

from config.settings import settings


def _client():
    if not all(
        [
            settings.x_api_key,
            settings.x_api_secret,
            settings.x_access_token,
            settings.x_access_token_secret,
        ]
    ):
        raise RuntimeError(
            "X is not configured: set X_API_KEY, X_API_SECRET, "
            "X_ACCESS_TOKEN and X_ACCESS_TOKEN_SECRET (X developer app + "
            "OAuth user tokens). X posting also historically needs a paid API tier."
        )
    try:
        import tweepy
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError("tweepy is not installed (pip install tweepy)") from exc
    return tweepy.Client(
        consumer_key=settings.x_api_key,
        consumer_secret=settings.x_api_secret,
        access_token=settings.x_access_token,
        access_token_secret=settings.x_access_token_secret,
    )


def post_tweet(text: str, *, media_paths: list[str] | None = None) -> dict:
    """Post one tweet (optionally with media). Returns {"ok", "post_id"}.

    Media upload uses the v1.1 API (tweepy.API) because v2 media upload
    needs separate handling; text posting uses the v2 client.
    """
    if not text or not text.strip():
        raise RuntimeError("Cannot post an empty tweet")
    if len(text) > 280:
        raise RuntimeError(f"Tweet is {len(text)} chars, over the 280 limit")
    # Wave 116: confine admin-supplied paths to the media root,
    # before any client/config work.
    safe_media_paths: list[str] = []
    if media_paths:
        if len(media_paths) > 4:
            raise RuntimeError("X allows at most 4 images per tweet")
        from backend.captions.burn import validate_media_path
        for path in media_paths:
            try:
                safe_media_paths.append(str(validate_media_path(path)))
            except ValueError:
                raise RuntimeError(
                    "Media files must be generated media in the media "
                    "library") from None
    client = _client()
    media_ids: list[str] = []
    if safe_media_paths:
        try:
            import tweepy
        except ImportError as exc:  # pragma: no cover - install guard
            raise RuntimeError("tweepy is not installed (pip install tweepy)") from exc
        api_v1 = tweepy.API(
            tweepy.OAuth1UserHandler(
                settings.x_api_key,
                settings.x_api_secret,
                settings.x_access_token,
                settings.x_access_token_secret,
            )
        )
        for safe_path in safe_media_paths:
            media = api_v1.media_upload(filename=safe_path)
            media_ids.append(str(media.media_id))
    try:
        resp = client.create_tweet(
            text=text, media_ids=media_ids or None
        )
    except Exception as exc:
        raise RuntimeError(f"X post failed: {exc}") from exc
    return {"ok": True, "platform": "x", "post_id": str(resp.data.get("id"))}


def post_thread(texts: list[str]) -> dict:
    """Post a thread (each entry <= 280 chars), chained by reply. Returns post ids."""
    if not texts:
        raise RuntimeError("post_thread needs at least one tweet")
    client = _client()
    ids: list[str] = []
    reply_to: str | None = None
    for text in texts:
        if len(text) > 280:
            raise RuntimeError(f"Thread entry is {len(text)} chars, over the 280 limit")
        try:
            resp = client.create_tweet(text=text, in_reply_to_tweet_id=reply_to)
        except Exception as exc:
            raise RuntimeError(f"X thread post failed at tweet {len(ids) + 1}: {exc}") from exc
        tweet_id = str(resp.data.get("id"))
        ids.append(tweet_id)
        reply_to = tweet_id
    return {"ok": True, "platform": "x", "post_ids": ids}
