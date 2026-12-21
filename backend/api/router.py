from __future__ import annotations

from fastapi import APIRouter, Depends
from backend.security.auth import require_user, require_admin
from backend.security.roles import enforce_workspace_role

from backend.api.routes.health import router as health_router
from backend.api.routes.pages import router as pages_router
from backend.api.routes.agents import router as agents_router
from backend.api.routes.posts import router as posts_router
from backend.api.routes.posts_list import router as posts_list_router
from backend.api.routes.posts_bulk import router as posts_bulk_router
from backend.api.routes.calendar import router as calendar_router
from backend.api.routes.notifications import router as notifications_router
from backend.api.routes.external_access import api_keys_router, webhooks_router
from backend.api.routes.content import router as content_router
from backend.api.routes.images import router as images_router
from backend.api.routes.media import router as media_router
from backend.api.routes.media_pools import router as media_pools_router
from backend.api.routes.scheduler import router as scheduler_router
from backend.api.routes.comments import router as comments_router
from backend.api.routes.engagement import router as engagement_router
from backend.api.routes.analytics import router as analytics_router
from backend.api.routes.dashboard import router as dashboard_router
from backend.api.routes.captions import router as captions_router
from backend.api.routes.integrations import router as integrations_router
from backend.api.routes.orchestrator import router as orchestrator_router
from backend.api.routes.templates import router as templates_router
from backend.api.routes.motion import router as motion_router
from backend.api.routes.influencers import router as influencers_router
from backend.api.routes.video_pipeline import router as video_pipeline_router
from backend.api.routes.manual import router as manual_router
from backend.api.routes.topics import router as topics_router
from backend.api.routes.drafts import router as drafts_router
from backend.api.routes.browser import router as browser_router
from backend.api.routes.vision import router as vision_router
from backend.api.routes.video import router as video_router
from backend.api.routes.stability import router as stability_router
from backend.api.routes.facebook_probe import router as facebook_probe_router
from backend.api.routes.account import router as account_router
from backend.api.routes.ai_settings import router as ai_settings_router
from backend.api.routes.jobs import router as jobs_router
from backend.api.routes.operations import router as operations_router
from backend.api.routes.learning import router as learning_router
from backend.api.routes.pacing import router as pacing_router
from backend.api.routes.ab import router as ab_router
from backend.api.routes.niches import router as niches_router
from backend.api.routes.workspace import router as workspace_router
from backend.api.routes.ideas import router as ideas_router
from backend.api.routes.series import router as series_router
from backend.api.routes.wave4 import search_router, health_router as agent_health_router, evergreen_router
from backend.api.routes.health_actions import agents_router as agent_bulk_router, operations_router as alert_bulk_router
from backend.api.routes.gateway import app_router as gateway_app_router
from backend.security.quotas import guard_legacy_generation
from backend.api.routes.feature_stack import (
    competitors_router, dm_router, team_router,
)

api_router = APIRouter(dependencies=[Depends(require_user), Depends(enforce_workspace_role)])
api_router.include_router(account_router, prefix="/account", tags=["account"])
api_router.include_router(ai_settings_router, prefix="/account/ai-settings", tags=["account"])
api_router.include_router(gateway_app_router, prefix="/gateway", tags=["gateway"])
api_router.include_router(jobs_router, prefix="/jobs", tags=["jobs"])
api_router.include_router(operations_router, prefix="/operations", tags=["operations"])
# /media-files is mounted in main.py outside api_router: signed URLs
# must work without a session (Wave 67); the handler auths itself.

api_router.include_router(pages_router, prefix="/pages", tags=["pages"])
api_router.include_router(agents_router, prefix="/agents", tags=["agents"])
api_router.include_router(influencers_router, prefix="/influencers", tags=["influencers"])
api_router.include_router(templates_router, prefix="/templates", tags=["templates"])
api_router.include_router(motion_router, prefix="/templates", tags=["templates"])
api_router.include_router(posts_router, prefix="/posts", tags=["posts"])
api_router.include_router(posts_list_router, prefix="/posts", tags=["posts"])
api_router.include_router(posts_bulk_router, prefix="/posts", tags=["posts"])
api_router.include_router(calendar_router, prefix="/calendar", tags=["calendar"])
api_router.include_router(notifications_router, prefix="/notifications", tags=["notifications"])
api_router.include_router(webhooks_router, prefix="/notifications/webhooks", tags=["webhooks"])
api_router.include_router(api_keys_router, prefix="/account/api-keys", tags=["account"])
api_router.include_router(content_router, prefix="/content", tags=["content"])
api_router.include_router(images_router, prefix="/images", tags=["images"], dependencies=[Depends(guard_legacy_generation)])
api_router.include_router(media_router, prefix="/media", tags=["media"])
api_router.include_router(media_pools_router, prefix="/media-pools", tags=["media pools"])
api_router.include_router(scheduler_router, prefix="/scheduler", tags=["scheduler"])
api_router.include_router(comments_router, prefix="/comments", tags=["comments"])
api_router.include_router(engagement_router, prefix="/engagement", tags=["engagement"])
api_router.include_router(analytics_router, prefix="/analytics", tags=["analytics"])
api_router.include_router(dashboard_router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(orchestrator_router, prefix="/orchestrator", tags=["orchestrator"])
api_router.include_router(captions_router, prefix="/captions", tags=["captions"])
api_router.include_router(integrations_router, prefix="/integrations", tags=["integrations"])
api_router.include_router(video_pipeline_router, prefix="/video-pipeline", tags=["video pipeline"])
api_router.include_router(manual_router, prefix="/manual", tags=["manual studio"])
api_router.include_router(topics_router, prefix="/topics", tags=["topics"])
api_router.include_router(drafts_router, prefix="/drafts", tags=["drafts"])
api_router.include_router(browser_router, prefix="/browser", tags=["browser"], dependencies=[Depends(guard_legacy_generation)])
api_router.include_router(vision_router, prefix="/vision", tags=["vision"], dependencies=[Depends(guard_legacy_generation)])
api_router.include_router(video_router, prefix="/video", tags=["video"], dependencies=[Depends(require_admin), Depends(guard_legacy_generation)])
api_router.include_router(stability_router, prefix="/stability", tags=["stability"], dependencies=[Depends(require_admin), Depends(guard_legacy_generation)])
api_router.include_router(facebook_probe_router, prefix="/facebook", tags=["facebook"])
api_router.include_router(learning_router, prefix="/learning", tags=["learning loop"])
api_router.include_router(pacing_router, prefix="/pacing", tags=["learning loop"])
api_router.include_router(ab_router, prefix="/ab", tags=["learning loop"])
api_router.include_router(niches_router, prefix="/niches", tags=["niche bank"])
api_router.include_router(workspace_router, prefix="/workspace", tags=["workspace"])
api_router.include_router(ideas_router, prefix="/ideas", tags=["ideas"])
api_router.include_router(series_router, prefix="/series", tags=["series"])
api_router.include_router(search_router, prefix="/search", tags=["search"])
api_router.include_router(agent_health_router, prefix="/agent-health", tags=["agents"])
api_router.include_router(agent_bulk_router, prefix="/agents", tags=["agents"])
api_router.include_router(alert_bulk_router, prefix="/operations", tags=["operations"])
api_router.include_router(evergreen_router, prefix="/evergreen", tags=["evergreen"])

api_router.include_router(team_router, prefix="/team", tags=["team"])
api_router.include_router(competitors_router, prefix="/competitors", tags=["competitors"])
api_router.include_router(dm_router, prefix="/dm-automation", tags=["dm automation"])
