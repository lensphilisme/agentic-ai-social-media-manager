from __future__ import annotations

from datetime import datetime

from typing import Annotated

from pydantic import Field
from backend.validation import StrictBaseModel


class PageConnectRequest(StrictBaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    platform: str = Field("facebook", max_length=50, description="Platform name, e.g. facebook")
    page_id: str = Field(pattern=r'^\d{1,32}$')
    access_token: str = Field(min_length=1, max_length=8192)
    page_name: str | None = Field(default=None, max_length=255)


class PageResponse(StrictBaseModel):
    id: int
    user_id: int
    platform: str
    page_id: str
    page_name: str | None = None
    instagram_id: str | None = None
    instagram_username: str | None = None
    # Set when Facebook last rejected this Page's access token; null means
    # no known problem. Lets the Pages screen show health + reconnect.
    credential_issue_at: datetime | None = None
    caption_language: str | None = None
    # Wave 34 derived truth (additive): a disconnected Page (token deleted)
    # is NOT "Facebook rejected access" even though disconnect stamps
    # credential_issue_at. token_stored never exposes the token itself.
    token_stored: bool = False
    connection_status: str = "unknown"  # connected|needs_reconnect|disconnected
    # linked|linked_paused|not_recorded|disconnected. "not_recorded" is
    # honest: manual-token connects never checked Instagram, so a null
    # link does not prove no Instagram account exists.
    instagram_status: str = "not_recorded"


class FacebookDiscoverRequest(StrictBaseModel):
    user_access_token: str = Field(min_length=1, max_length=8192, description="Facebook user access token (not stored)")


class FacebookDiscoveredPage(StrictBaseModel):
    page_id: str
    page_name: str | None = None


class FacebookDiscoverResponse(StrictBaseModel):
    pages: list[FacebookDiscoveredPage]


class FacebookDiscoveredGroup(StrictBaseModel):
    group_id: str
    group_name: str | None = None
    privacy: str | None = None
    administrator: bool | None = None


class FacebookDiscoverGroupsResponse(StrictBaseModel):
    groups: list[FacebookDiscoveredGroup]


class FacebookConnectFromUserTokenRequest(StrictBaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    user_access_token: str = Field(min_length=1, max_length=8192, description="Facebook user access token (not stored)")
    page_ids: list[Annotated[str, Field(max_length=32)]] | None = Field(None, max_length=2000, description="If omitted, connect all discovered pages")


class FacebookConnectGroupsFromUserTokenRequest(StrictBaseModel):
    user_id: int = Field(..., description="Owner user id (MVP: no auth yet)")
    user_access_token: str = Field(..., max_length=8192, description="Facebook user access token (not stored)")
    group_ids: list[Annotated[str, Field(max_length=32)]] | None = Field(None, max_length=500, description="If omitted, connect all discovered groups")


class BulkConnectResponse(StrictBaseModel):
    pages: list[PageResponse]
    # Selected ids Facebook did not return / gave no token for. Empty on a
    # full success; a partial connect must never look like a full one.
    skipped_page_ids: list[str] = Field(default_factory=list)


class PageBulkSettingsRequest(StrictBaseModel):
    """Bulk per-Page settings. Only fields actually sent are applied
    (model_fields_set): caption_language=null clears the override back to
    "inherit agent", while omitting it leaves languages untouched. Story /
    Instagram defaults live on agents, so those flags apply to every agent
    feeding a selected Page (reported back as agents_updated)."""
    page_ids: list[int] = Field(..., min_length=1, max_length=100)
    caption_language: str | None = Field(default=None, max_length=16)
    story_enabled: bool | None = None
    story_share_all_posts: bool | None = None
    instagram_crosspost_enabled: bool | None = None


class PageBulkSettingsResult(StrictBaseModel):
    page_id: int
    ok: bool
    detail: str = ""


class PageBulkSettingsResponse(StrictBaseModel):
    results: list[PageBulkSettingsResult]
    updated: int
    agents_updated: int


# Facebook Login OAuth (see backend/integrations/facebook/oauth.py). Page
# tokens never appear in any of these payloads: discovery returns an opaque
# handle and the connect call trades it for the selected Pages.
class FacebookOAuthStatusResponse(StrictBaseModel):
    configured: bool


class FacebookOAuthStartRequest(StrictBaseModel):
    user_id: int = Field(..., description="Signed-in account ID")


class FacebookOAuthStartResponse(StrictBaseModel):
    authorization_url: str


class FacebookOAuthCompleteRequest(StrictBaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    code: str = Field(min_length=1, max_length=4096)
    state: str = Field(min_length=1, max_length=4096)


class FacebookOAuthDiscoveredPage(StrictBaseModel):
    page_id: str
    page_name: str | None = None
    instagram_id: str | None = None
    instagram_username: str | None = None
    already_connected: bool = False


class FacebookOAuthCompleteResponse(StrictBaseModel):
    handle: str
    pages: list[FacebookOAuthDiscoveredPage]


class FacebookOAuthConnectRequest(StrictBaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    handle: str = Field(min_length=1, max_length=512)
    page_ids: list[str] | None = Field(
        None, max_length=2000, description="If omitted/null, connect all discovered pages"
    )


class PageLanguageRequest(StrictBaseModel):
    # null clears the override (inherit the agent language)
    caption_language: str | None = Field(default=None, max_length=16)
