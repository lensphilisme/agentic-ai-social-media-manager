from __future__ import annotations

from datetime import datetime

from pydantic import Field
from backend.validation import StrictBaseModel


class PageConnectRequest(StrictBaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    platform: str = Field("facebook", description="Platform name, e.g. facebook")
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
    page_ids: list[str] | None = Field(None, max_length=2000, description="If omitted, connect all discovered pages")


class FacebookConnectGroupsFromUserTokenRequest(StrictBaseModel):
    user_id: int = Field(..., description="Owner user id (MVP: no auth yet)")
    user_access_token: str = Field(..., description="Facebook user access token (not stored)")
    group_ids: list[str] | None = Field(None, max_length=500, description="If omitted, connect all discovered groups")


class BulkConnectResponse(StrictBaseModel):
    pages: list[PageResponse]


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
    caption_language: str | None = None
