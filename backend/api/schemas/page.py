from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class PageConnectRequest(BaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    platform: str = Field("facebook", description="Platform name, e.g. facebook")
    page_id: str = Field(pattern=r'^\d{1,32}$')
    access_token: str = Field(min_length=1, max_length=8192)
    page_name: str | None = Field(default=None, max_length=255)


class PageResponse(BaseModel):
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


class FacebookDiscoverRequest(BaseModel):
    user_access_token: str = Field(min_length=1, max_length=8192, description="Facebook user access token (not stored)")


class FacebookDiscoveredPage(BaseModel):
    page_id: str
    page_name: str | None = None


class FacebookDiscoverResponse(BaseModel):
    pages: list[FacebookDiscoveredPage]


class FacebookDiscoveredGroup(BaseModel):
    group_id: str
    group_name: str | None = None
    privacy: str | None = None
    administrator: bool | None = None


class FacebookDiscoverGroupsResponse(BaseModel):
    groups: list[FacebookDiscoveredGroup]


class FacebookConnectFromUserTokenRequest(BaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    user_access_token: str = Field(min_length=1, max_length=8192, description="Facebook user access token (not stored)")
    page_ids: list[str] | None = Field(None, max_length=2000, description="If omitted, connect all discovered pages")


class FacebookConnectGroupsFromUserTokenRequest(BaseModel):
    user_id: int = Field(..., description="Owner user id (MVP: no auth yet)")
    user_access_token: str = Field(..., description="Facebook user access token (not stored)")
    group_ids: list[str] | None = Field(None, description="If omitted, connect all discovered groups")


class BulkConnectResponse(BaseModel):
    pages: list[PageResponse]


# Facebook Login OAuth (see backend/integrations/facebook/oauth.py). Page
# tokens never appear in any of these payloads: discovery returns an opaque
# handle and the connect call trades it for the selected Pages.
class FacebookOAuthStatusResponse(BaseModel):
    configured: bool


class FacebookOAuthStartRequest(BaseModel):
    user_id: int = Field(..., description="Signed-in account ID")


class FacebookOAuthStartResponse(BaseModel):
    authorization_url: str


class FacebookOAuthCompleteRequest(BaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    code: str = Field(min_length=1, max_length=4096)
    state: str = Field(min_length=1, max_length=4096)


class FacebookOAuthDiscoveredPage(BaseModel):
    page_id: str
    page_name: str | None = None
    instagram_id: str | None = None
    instagram_username: str | None = None
    already_connected: bool = False


class FacebookOAuthCompleteResponse(BaseModel):
    handle: str
    pages: list[FacebookOAuthDiscoveredPage]


class FacebookOAuthConnectRequest(BaseModel):
    user_id: int = Field(..., description="Signed-in account ID")
    handle: str = Field(min_length=1, max_length=512)
    page_ids: list[str] | None = Field(
        None, max_length=2000, description="If omitted/null, connect all discovered pages"
    )
