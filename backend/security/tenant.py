"""Apply ownership at the API session boundary; background worker sessions remain unscoped.

Both reads and ORM bulk updates/deletes are filtered. Flush validation prevents
cross-tenant foreign keys and forged user_id fields in new/edited objects.
"""
from fastapi import HTTPException
from sqlalchemy import and_, event, select
from sqlalchemy.orm import Session, with_loader_criteria

from backend.models.user import User
from backend.models.page import Page
from backend.models.agent import Agent
from backend.models.post import Post
from backend.models.comment import Comment
from backend.models.analytics import Analytics
from backend.models.page_metric import PageMetric
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.media_asset import MediaAsset
from backend.models.agent_action_log import AgentActionLog
from backend.models.draft import Draft
from backend.models.draft_variant import DraftVariant
from backend.models.engagement_task import EngagementTask
from backend.models.auth_session import AuthSession
from backend.models.user_ai_setting import UserAiSetting
from backend.models.user_workspace import CaptionStylePreset, OnboardingState
from backend.models.wave4 import ContentIdea, TemplatePreference, UserTemplateStyle
from backend.models.content_series import ContentSeries, ContentSeriesPart
from backend.models.ab_test import ABTest, ABTestResult
from backend.models.ai_video_job import AiVideoJob
from backend.models.caption_job import CaptionJob
from backend.models.channel_asset import ChannelAsset
from backend.models.keyword_action import KeywordAction
from backend.models.instagram_metric import InstagramMetric
from backend.models.media_pool import MediaPoolItem
from backend.models.feature_stack import CompetitorPage, CompetitorSnapshot, DmSendAttempt
from backend.models.orchestrator_run import OrchestratorRun
from backend.models.sub_score import SubScore
from backend.models.notification import Notification
from backend.models.external_access import ApiKey, WebhookDelivery, WebhookEndpoint
from backend.models.operations import Job, ReplyAttempt, SecurityEvent, AlertAcknowledgement, GenerationUsage, GenerationLease


def _criteria(uid: int) -> dict:
    pages = select(Page.id).where(Page.user_id == uid)
    agents = select(Agent.id).where(Agent.user_id == uid)
    posts = select(Post.id).where(Post.page_id.in_(pages))
    drafts = select(Draft.id).where(Draft.page_id.in_(pages))
    # Agent-owned learning-loop rows. A NULL agent_id (legacy "global"
    # ABTest/SubScore) matches no tenant: fail closed in scoped sessions;
    # unscoped background workers still see them.
    ab_tests = select(ABTest.id).where(ABTest.agent_id.in_(agents))
    competitors = select(CompetitorPage.id).where(CompetitorPage.user_id == uid)
    series = select(ContentSeries.id).where(ContentSeries.user_id == uid)
    return {
        User: User.id == uid, Page: Page.user_id == uid, Agent: Agent.user_id == uid,
        AuthSession: AuthSession.user_id == uid, UserAiSetting: UserAiSetting.user_id == uid,
        CaptionStylePreset: CaptionStylePreset.user_id == uid, OnboardingState: OnboardingState.user_id == uid,
        UserTemplateStyle: UserTemplateStyle.user_id == uid, TemplatePreference: TemplatePreference.user_id == uid, ContentIdea: ContentIdea.user_id == uid, EngagementTask: EngagementTask.user_id == uid,
        Notification: Notification.user_id == uid,
        ApiKey: ApiKey.user_id == uid,
        WebhookEndpoint: WebhookEndpoint.user_id == uid,
        WebhookDelivery: WebhookDelivery.user_id == uid,
        ContentSeries: ContentSeries.user_id == uid,
        ContentSeriesPart: ContentSeriesPart.series_id.in_(series),
        Job: Job.user_id == uid, ReplyAttempt: ReplyAttempt.user_id == uid,
        SecurityEvent: SecurityEvent.user_id == uid, AlertAcknowledgement: AlertAcknowledgement.user_id == uid,
        GenerationUsage: GenerationUsage.user_id == uid,
        GenerationLease: GenerationLease.user_id == uid,
        Post: Post.page_id.in_(pages), Draft: Draft.page_id.in_(pages), PageMetric: PageMetric.page_id.in_(pages),
        Topic: Topic.agent_id.in_(agents), TopicSource: TopicSource.agent_id.in_(agents),
        MediaAsset: MediaAsset.agent_id.in_(agents), AgentActionLog: AgentActionLog.agent_id.in_(agents),
        Comment: Comment.post_id.in_(posts), Analytics: Analytics.post_id.in_(posts),
        DraftVariant: DraftVariant.draft_id.in_(drafts),
        ABTest: ABTest.agent_id.in_(agents),
        ABTestResult: ABTestResult.ab_test_id.in_(ab_tests),
        KeywordAction: KeywordAction.agent_id.in_(agents),
        CompetitorPage: CompetitorPage.user_id == uid,
        CompetitorSnapshot: CompetitorSnapshot.competitor_id.in_(competitors),
        DmSendAttempt: DmSendAttempt.agent_id.in_(agents),
        SubScore: SubScore.agent_id.in_(agents),
        ChannelAsset: and_(ChannelAsset.user_id == uid,
                           ChannelAsset.agent_id.in_(agents)),
        AiVideoJob: AiVideoJob.user_id == uid,
        # Wave 19: these two were missing — routes filtered manually,
        # but any scoped query that forgot the filter leaked across
        # tenants. MediaPoolItem is user-owned; InstagramMetric hangs
        # off an owned post (and page).
        MediaPoolItem: MediaPoolItem.user_id == uid,
        InstagramMetric: InstagramMetric.post_id.in_(posts),
        CaptionJob: CaptionJob.user_id == uid,
        OrchestratorRun: and_(OrchestratorRun.user_id == uid,
                              OrchestratorRun.agent_id.in_(agents)),
    }


def scope_session(db: Session, user_id: int) -> None:
    db.info["tenant_id"] = int(user_id)


@event.listens_for(Session, "do_orm_execute")
def _filter_ownership(execute_state) -> None:
    uid = execute_state.session.info.get("tenant_id")
    if uid is None:
        return
    execute_state.statement = execute_state.statement.options(*[
        with_loader_criteria(model, criterion, include_aliases=True)
        for model, criterion in _criteria(uid).items()
    ])


@event.listens_for(Session, "before_flush")
def _check_ownership(db: Session, _context, _instances) -> None:
    uid = db.info.get("tenant_id")
    if uid is None:
        return
    criteria = _criteria(uid)
    from backend.models.content_series import ContentSeries as _Series
    from backend.models.external_access import WebhookEndpoint as _Webhook
    from backend.models.feature_stack import CompetitorPage as _Competitor

    parents = {"agent_id": Agent, "page_id": Page, "post_id": Post,
               "draft_id": Draft, "source_id": TopicSource,
               "ab_test_id": ABTest, "series_id": _Series,
               "competitor_id": _Competitor, "endpoint_id": _Webhook}
    for obj in set(db.new) | set(db.dirty) | set(db.deleted):
        if hasattr(obj, "user_id") and obj.user_id != uid:
            raise HTTPException(403, "Resource does not belong to the signed-in user")
        # MediaBlob-style ownership column (wave 19): a scoped session
        # must not write a blob owned by another tenant. NULL (system
        # media) stays allowed here; serving gates it by key pattern.
        owner_user_id = getattr(obj, "owner_user_id", None)
        if owner_user_id is not None and owner_user_id != uid:
            raise HTTPException(403, "Resource does not belong to the signed-in user")
        if isinstance(obj, User) and obj.id != uid:
            raise HTTPException(403, "Resource does not belong to the signed-in user")
        for attr, parent in parents.items():
            # The entity's OWN id column is not a foreign key: a Page's
            # ``page_id`` is its platform string id, not a FK to pages.
            # (Phase 2 hit this: assigning agent.pages dirties the Page
            # objects via the backref, and the old code looked up
            # Page.id == "anna-ig" and 404'd.) Only check FK references.
            if isinstance(obj, parent):
                continue
            parent_id = getattr(obj, attr, None)
            if parent_id is None:
                continue
            # Core connection queries avoid the session identity map and autoflush.
            owned = db.connection().execute(select(parent.id).where(parent.id == parent_id, criteria[parent])).first()
            if not owned:
                raise HTTPException(404, "Parent resource not found")
