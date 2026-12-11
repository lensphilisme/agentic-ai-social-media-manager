"""TikTok RESEARCH ONLY — trends, creators, viral sounds/formats.

Source: vendor/TikTok-Api (MIT), unofficial wrapper. There is deliberately
NO posting function in this module: TikTokApi is not a posting API, using it
to publish risks bans and breaks often. Production TikTok posting uses the
official TikTok Content Posting API with a registered developer app (see
vendor/Open-Dispatch adapters/tiktok.py for the reference implementation —
that adapter is also disabled until its credentials are configured).

Research output feeds the content engine (what is trending in the niche),
never a publisher.
"""
from __future__ import annotations

from config.settings import settings


def _api():
    try:
        from TikTokApi import TikTokApi
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError("TikTokApi is not installed (pip install TikTokApi)") from exc
    kwargs: dict = {}
    if settings.tiktok_ms_token:
        kwargs["ms_token"] = settings.tiktok_ms_token
    try:
        return TikTokApi(**kwargs)
    except Exception as exc:
        raise RuntimeError(
            "Could not start a TikTok research session (TikTok may be "
            f"blocking unofficial access): {exc}"
        ) from exc


def trending_videos(*, count: int = 10) -> dict:
    """Return trending video metadata (id, author, stats, music) — research only."""
    if count < 1 or count > 50:
        raise RuntimeError("count must be between 1 and 50")
    api = _api()
    try:
        videos = []
        async def _collect():
            async for video in api.trending_videos(count=count):
                info = video.as_dict
                stats = info.get("stats", {})
                videos.append(
                    {
                        "id": str(info.get("id")),
                        "author": (info.get("author") or {}).get("uniqueId"),
                        "desc": (info.get("desc") or "")[:280],
                        "plays": stats.get("playCount"),
                        "likes": stats.get("diggCount"),
                        "shares": stats.get("shareCount"),
                        "music": (info.get("music") or {}).get("title"),
                    }
                )
        import asyncio

        asyncio.run(_collect())
    except Exception as exc:
        raise RuntimeError(f"TikTok trending lookup failed: {exc}") from exc
    finally:
        try:
            import asyncio

            asyncio.run(api.close_sessions())
        except Exception:
            pass
    return {"ok": True, "source": "tiktok-research", "videos": videos}


def search_hashtag(tag: str, *, count: int = 10) -> dict:
    """Search a hashtag for recent videos — research only (niche discovery)."""
    if not tag or not tag.strip():
        raise RuntimeError("search_hashtag needs a hashtag")
    api = _api()
    try:
        videos = []
        async def _collect():
            hashtag = api.hashtag(name=tag.strip().lstrip("#"))
            async for video in hashtag.videos(count=count):
                info = video.as_dict
                videos.append(
                    {
                        "id": str(info.get("id")),
                        "author": (info.get("author") or {}).get("uniqueId"),
                        "desc": (info.get("desc") or "")[:280],
                        "plays": (info.get("stats") or {}).get("playCount"),
                    }
                )
        import asyncio

        asyncio.run(_collect())
    except Exception as exc:
        raise RuntimeError(f"TikTok hashtag search failed: {exc}") from exc
    finally:
        try:
            import asyncio

            asyncio.run(api.close_sessions())
        except Exception:
            pass
    return {"ok": True, "source": "tiktok-research", "hashtag": tag, "videos": videos}
