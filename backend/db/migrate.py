from __future__ import annotations

from sqlalchemy import text

from backend.db.session import engine
from backend.db.private_accounts_migration import upgrade, record_versions


def run_migrations() -> None:
    """
    Lightweight idempotent migrations for the MVP.

    This avoids "schema drift" when using persisted Postgres volumes and keeps the platform
    in a runnable state without requiring a full Alembic setup yet.
    """

    from backend.models.base import Base
    import backend.models  # noqa: F401
    from backend.models import draft, draft_variant, engagement_task, agent_action_log, ab_test  # noqa: F401

    # SQLite dev mode: use SQLAlchemy to create missing tables.
    if engine.dialect.name == "sqlite":
        from backend.models.base import Base

        # Ensure models are imported so metadata is complete.
        from backend.models.agent import Agent  # noqa: F401
        from backend.models.analytics import Analytics  # noqa: F401
        from backend.models.comment import Comment  # noqa: F401
        from backend.models.page import Page  # noqa: F401
        from backend.models.post import Post  # noqa: F401
        from backend.models.user import User  # noqa: F401
        from backend.models.media_asset import MediaAsset  # noqa: F401
        from backend.models.gateway_request import GatewayRequest  # noqa: F401
        from backend.models.page_metric import PageMetric  # noqa: F401
        from backend.models.topic_source import TopicSource  # noqa: F401
        from backend.models.topic import Topic  # noqa: F401
        from backend.models.draft import Draft  # noqa: F401
        from backend.models.draft_variant import DraftVariant  # noqa: F401
        from backend.models.agent_action_log import AgentActionLog  # noqa: F401
        from backend.models.engagement_task import EngagementTask  # noqa: F401
        from backend.models.caption_job import CaptionJob  # noqa: F401
        from backend.models.channel_asset import ChannelAsset  # noqa: F401
        from backend.models.orchestrator_run import OrchestratorRun  # noqa: F401
        from backend.models.sub_score import SubScore  # noqa: F401
        from backend.models.niche_pacing import NichePacing  # noqa: F401
        from backend.models.pacing_log import PacingLog  # noqa: F401
        from backend.models.ab_test import ABTest, ABTestResult  # noqa: F401

        Base.metadata.create_all(bind=engine)

        # SQLite note: create_all does not add new columns to existing tables.
        # For MVP dev mode we apply a small set of additive ALTER TABLE migrations here.
        def _sqlite_column_names(conn, table: str) -> set[str]:
            rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            # PRAGMA table_info returns: (cid, name, type, notnull, dflt_value, pk)
            return {str(r[1]) for r in rows}

        def _sqlite_add_column_if_missing(conn, table: str, col: str, col_ddl: str) -> None:
            cols = _sqlite_column_names(conn, table)
            if col in cols:
                return
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {col_ddl}"))

        with engine.begin() as conn:
            upgrade(conn)
            # Per-user AI provider settings (Account -> AI provider).
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS user_ai_settings (
                  id INTEGER PRIMARY KEY,
                  user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                  provider VARCHAR(32) NOT NULL DEFAULT 'env',
                  api_key_encrypted TEXT,
                  api_key_provider VARCHAR(32),
                  api_key_last4 VARCHAR(4),
                  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""))
            _sqlite_add_column_if_missing(conn, "topics", "claimed_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "topic_sources", "last_success_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "topic_sources", "last_error", "TEXT")
            _sqlite_add_column_if_missing(conn, "topic_sources", "consecutive_failures", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "topic_sources", "next_retry_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "jobs", "dispatched_at", "TIMESTAMP")

            # pages: Instagram account linked via Facebook Login discovery
            _sqlite_add_column_if_missing(conn, "pages", "instagram_id", "VARCHAR(128)")
            _sqlite_add_column_if_missing(conn, "pages", "instagram_username", "VARCHAR(255)")

            # comments
            _sqlite_add_column_if_missing(conn, "comments", "replied_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "comments", "platform_reply_id", "TEXT")
            _sqlite_add_column_if_missing(conn, "comments", "parent_comment_id", "TEXT")
            # Wave 3B comments inbox + engagement queue
            _sqlite_add_column_if_missing(conn, "comments", "category", "VARCHAR(50)")
            _sqlite_add_column_if_missing(conn, "comments", "sentiment_label", "VARCHAR(50)")
            _sqlite_add_column_if_missing(conn, "comments", "classification_confidence", "REAL")
            _sqlite_add_column_if_missing(conn, "agents", "auto_reply_rules", "TEXT NOT NULL DEFAULT '{}'")
            _sqlite_add_column_if_missing(conn, "agent_action_logs", "comment_id", "INTEGER")
            _sqlite_add_column_if_missing(conn, "agent_action_logs", "detail", "TEXT NOT NULL DEFAULT '{}'")
            _sqlite_add_column_if_missing(conn, "engagement_tasks", "priority", "INTEGER NOT NULL DEFAULT 1")
            _sqlite_add_column_if_missing(conn, "engagement_tasks", "attempt_count", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "engagement_tasks", "last_error", "TEXT")
            _sqlite_add_column_if_missing(conn, "engagement_tasks", "last_attempt_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "engagement_tasks", "next_retry_at", "TIMESTAMP")

            # posts approval fields
            _sqlite_add_column_if_missing(conn, "posts", "approved", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "posts", "approved_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "posts", "error_message", "TEXT")
            _sqlite_add_column_if_missing(conn, "posts", "media_urls", "TEXT NOT NULL DEFAULT '[]'")
            _sqlite_add_column_if_missing(conn, "posts", "publish_started_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "posts", "generation_key", "VARCHAR(128)")
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_posts_generation_key ON posts(generation_key)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_posts_platform_post_id ON posts(platform_post_id)"))

            # agents guardrails + limits
            _sqlite_add_column_if_missing(conn, "agents", "guardrails", "TEXT NOT NULL DEFAULT '{}'")
            _sqlite_add_column_if_missing(conn, "agents", "template_mix", "TEXT NOT NULL DEFAULT '{}'")
            _sqlite_add_column_if_missing(conn, "agents", "quote_template_mix", "TEXT NOT NULL DEFAULT '{}'")
            _sqlite_add_column_if_missing(conn, "agents", "permanent_hashtags", "TEXT NOT NULL DEFAULT '[]'")
            _sqlite_add_column_if_missing(conn, "agents", "hashtag_bank", "TEXT NOT NULL DEFAULT '[]'")
            _sqlite_add_column_if_missing(conn, "agents", "hashtags_per_post", "INTEGER NOT NULL DEFAULT 4")
            _sqlite_add_column_if_missing(conn, "agents", "max_replies_per_hour", "INTEGER NOT NULL DEFAULT 15")
            _sqlite_add_column_if_missing(conn, "agents", "autolike_enabled", "INTEGER NOT NULL DEFAULT 1")
            _sqlite_add_column_if_missing(conn, "agents", "like_comments_enabled", "INTEGER NOT NULL DEFAULT 1")
            _sqlite_add_column_if_missing(conn, "agents", "max_likes_per_hour", "INTEGER NOT NULL DEFAULT 60")
            _sqlite_add_column_if_missing(conn, "agents", "pin_enabled", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "agents", "pin_min_like_count", "INTEGER NOT NULL DEFAULT 3")
            _sqlite_add_column_if_missing(conn, "agents", "pin_top_n", "INTEGER NOT NULL DEFAULT 1")
            _sqlite_add_column_if_missing(conn, "agents", "instructions", "TEXT NOT NULL DEFAULT ''")
            # Stories
            _sqlite_add_column_if_missing(conn, "agents", "story_enabled", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "agents", "story_share_all_posts", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "agents", "story_delay_seconds", "INTEGER NOT NULL DEFAULT 20")
            _sqlite_add_column_if_missing(conn, "agents", "story_template", "TEXT NOT NULL DEFAULT 'twitter_dark'")
            # Recently used headlines cache
            _sqlite_add_column_if_missing(conn, "agents", "recent_headlines", "TEXT NOT NULL DEFAULT '[]'")
            _sqlite_add_column_if_missing(conn, "agents", "recent_headlines_days", "INTEGER NOT NULL DEFAULT 10")
            # Phase 2 — influencer fields (niche, Eliza-style persona, preferred templates)
            _sqlite_add_column_if_missing(conn, "agents", "niche", "TEXT NOT NULL DEFAULT ''")
            _sqlite_add_column_if_missing(conn, "agents", "persona", "TEXT NOT NULL DEFAULT '{}'")
            _sqlite_add_column_if_missing(conn, "agents", "preferred_templates", "TEXT NOT NULL DEFAULT '[]'")
            # Template bank — per-influencer palette override + watermark
            _sqlite_add_column_if_missing(conn, "agents", "template_colors", "TEXT NOT NULL DEFAULT '{}'")
            # Caption style editor — per-influencer caption overrides
            _sqlite_add_column_if_missing(conn, "agents", "caption_styles", "TEXT NOT NULL DEFAULT '{}'")
            _sqlite_add_column_if_missing(conn, "agents", "watermark_enabled", "INTEGER NOT NULL DEFAULT 1")
            _sqlite_add_column_if_missing(conn, "agents", "watermark_text", "TEXT NOT NULL DEFAULT ''")
            _sqlite_add_column_if_missing(conn, "agents", "watermark_position", "TEXT NOT NULL DEFAULT 'bottom-right'")
            _sqlite_add_column_if_missing(conn, "agents", "watermark_logo", "TEXT NOT NULL DEFAULT ''")

            # P3 learning loop — A/B template selection
            _sqlite_add_column_if_missing(conn, "draft_variants", "template_key", "VARCHAR(128)")
            _sqlite_add_column_if_missing(conn, "posts", "content_json", "TEXT")
            _sqlite_add_column_if_missing(conn, "posts", "story_share", "INTEGER")
            _sqlite_add_column_if_missing(conn, "posts", "template_key", "VARCHAR(128)")
            _sqlite_add_column_if_missing(conn, "posts", "ab_test_id", "INTEGER")
            _sqlite_add_column_if_missing(conn, "agents", "instagram_crosspost_enabled", "INTEGER")
            _sqlite_add_column_if_missing(conn, "posts", "instagram_media_id", "VARCHAR(128)")
            _sqlite_add_column_if_missing(conn, "posts", "instagram_status", "VARCHAR(32)")
            _sqlite_add_column_if_missing(conn, "posts", "instagram_caption_truncated", "INTEGER NOT NULL DEFAULT 0")
            # Wave 4 evergreen recycling (default off)
            _sqlite_add_column_if_missing(conn, "posts", "evergreen", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "posts", "evergreen_cooldown_days", "INTEGER NOT NULL DEFAULT 30")
            _sqlite_add_column_if_missing(conn, "posts", "evergreen_max_recycles", "INTEGER NOT NULL DEFAULT 6")
            _sqlite_add_column_if_missing(conn, "posts", "evergreen_recycle_count", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "posts", "evergreen_last_recycled_at", "TIMESTAMP")
            _sqlite_add_column_if_missing(conn, "posts", "evergreen_vary_caption", "INTEGER NOT NULL DEFAULT 0")
            _sqlite_add_column_if_missing(conn, "posts", "evergreen_source_id", "INTEGER")
            # Item 4: draft age for carousel orphan cleanup (NULL = unknown age)
            _sqlite_add_column_if_missing(conn, "posts", "created_at", "TIMESTAMP")
            try:
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_pages_user_platform_page_id ON pages(user_id, platform, page_id)"))
            except Exception:
                pass

            # Safety: never allow empty-content posts to be enqueued/published.
            try:
                conn.execute(
                    text(
                        "UPDATE posts SET post_status='failed' "
                        "WHERE (content IS NULL OR TRIM(content)='') AND post_status IN ('queued','scheduled')"
                    )
                )
            except Exception:
                pass

            # Multi-page agents: backfill the M2M selection from the legacy
            # primary page so every agent's selected pages are explicit.
            # Idempotent; the primary is always part of the selection.
            try:
                conn.execute(
                    text(
                        "INSERT INTO agent_pages (agent_id, page_id) "
                        "SELECT a.id, a.page_id FROM agents a "
                        "WHERE a.page_id IS NOT NULL AND NOT EXISTS ("
                        "  SELECT 1 FROM agent_pages ap "
                        "  WHERE ap.agent_id = a.id AND ap.page_id = a.page_id)"
                    )
                )
            except Exception:
                pass

            record_versions(conn)
        return

    stmts: list[str] = [
        # Per-user AI provider settings (Account -> AI provider); the key
        # column holds Fernet ciphertext only.
        """
        CREATE TABLE IF NOT EXISTS user_ai_settings (
          id SERIAL PRIMARY KEY,
          user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
          provider VARCHAR(32) NOT NULL DEFAULT 'env',
          api_key_encrypted TEXT,
          api_key_provider VARCHAR(32),
          api_key_last4 VARCHAR(4),
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_user_ai_settings_user_id ON user_ai_settings(user_id);",
        "ALTER TABLE topics ADD COLUMN IF NOT EXISTS claimed_at TIMESTAMPTZ;",
        "ALTER TABLE topic_sources ADD COLUMN IF NOT EXISTS last_success_at TIMESTAMPTZ;",
        "ALTER TABLE topic_sources ADD COLUMN IF NOT EXISTS last_error TEXT;",
        "ALTER TABLE topic_sources ADD COLUMN IF NOT EXISTS consecutive_failures INTEGER NOT NULL DEFAULT 0;",
        "ALTER TABLE topic_sources ADD COLUMN IF NOT EXISTS next_retry_at TIMESTAMPTZ;",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS dispatched_at TIMESTAMPTZ;",
        "CREATE TABLE IF NOT EXISTS app_settings (key VARCHAR(128) PRIMARY KEY, value TEXT NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());",
        # Pages: avoid duplicate connections per user/platform/page_id
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_pages_user_platform_page_id ON pages(user_id, platform, page_id);",
        # Pages: Instagram account linked via Facebook Login discovery
        "ALTER TABLE pages ADD COLUMN IF NOT EXISTS instagram_id VARCHAR(128);",
        "ALTER TABLE pages ADD COLUMN IF NOT EXISTS instagram_username VARCHAR(255);",
        # Agents guardrails
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS guardrails JSONB NOT NULL DEFAULT '{}'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS template_mix JSONB NOT NULL DEFAULT '{}'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS quote_template_mix JSONB NOT NULL DEFAULT '{}'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS permanent_hashtags JSONB NOT NULL DEFAULT '[]'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS hashtag_bank JSONB NOT NULL DEFAULT '[]'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS hashtags_per_post INTEGER NOT NULL DEFAULT 4;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS max_replies_per_hour INTEGER NOT NULL DEFAULT 15;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS autolike_enabled BOOLEAN NOT NULL DEFAULT TRUE;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS like_comments_enabled BOOLEAN NOT NULL DEFAULT TRUE;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS max_likes_per_hour INTEGER NOT NULL DEFAULT 60;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS pin_enabled BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS pin_min_like_count INTEGER NOT NULL DEFAULT 3;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS pin_top_n INTEGER NOT NULL DEFAULT 1;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS instructions TEXT NOT NULL DEFAULT '';",
        # Stories
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS story_enabled BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS story_share_all_posts BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS story_delay_seconds INTEGER NOT NULL DEFAULT 20;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS story_template VARCHAR(50) NOT NULL DEFAULT 'twitter_dark';",
        # Recently used headlines cache
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS recent_headlines JSONB NOT NULL DEFAULT '[]'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS recent_headlines_days INTEGER NOT NULL DEFAULT 10;",
        # Phase 2 — influencer fields (niche, Eliza-style persona, preferred templates)
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS niche VARCHAR(255) NOT NULL DEFAULT '';",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS persona JSONB NOT NULL DEFAULT '{}'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS preferred_templates JSONB NOT NULL DEFAULT '[]'::jsonb;",
        # Template bank — per-influencer palette override + watermark
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS template_colors JSONB NOT NULL DEFAULT '{}'::jsonb;",
        # Caption style editor — per-influencer caption overrides
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS caption_styles JSONB NOT NULL DEFAULT '{}'::jsonb;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS watermark_enabled BOOLEAN NOT NULL DEFAULT TRUE;",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS watermark_text VARCHAR(255) NOT NULL DEFAULT '';",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS watermark_position VARCHAR(50) NOT NULL DEFAULT 'bottom-right';",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS watermark_logo VARCHAR(500) NOT NULL DEFAULT '';",
        # Phase 2 — influencer <-> page selection (many-to-many)
        """
        CREATE TABLE IF NOT EXISTS agent_pages (
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
          PRIMARY KEY (agent_id, page_id)
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_agent_pages_page_id ON agent_pages(page_id);",
        # Phase 2 — per-channel adapted assets
        """
        CREATE TABLE IF NOT EXISTS channel_assets (
          id SERIAL PRIMARY KEY,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          post_id INTEGER REFERENCES posts(id) ON DELETE SET NULL,
          thread_id VARCHAR(128),
          platform VARCHAR(50) NOT NULL,
          page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
          form VARCHAR(50) NOT NULL,
          template_id VARCHAR(100),
          media_path TEXT,
          text TEXT NOT NULL DEFAULT '',
          series_id VARCHAR(64),
          series_part INTEGER,
          series_total INTEGER,
          source VARCHAR(50) NOT NULL DEFAULT 'draft',
          source_url TEXT,
          status VARCHAR(50) NOT NULL DEFAULT 'scheduled',
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_channel_assets_agent_id ON channel_assets(agent_id);",
        "CREATE INDEX IF NOT EXISTS idx_channel_assets_series_id ON channel_assets(series_id);",
        # P3 learning loop — A/B template selection (tables via create_all)
        "ALTER TABLE draft_variants ADD COLUMN IF NOT EXISTS template_key VARCHAR(128);",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS content_json JSONB;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS story_share BOOLEAN;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS template_key VARCHAR(128);",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS ab_test_id INTEGER;",
        # IG crosspost: existing agents stay NULL (explicit opt-in), new default ON in app.
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS instagram_crosspost_enabled BOOLEAN;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS instagram_media_id VARCHAR(128);",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS instagram_status VARCHAR(32);",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS instagram_caption_truncated BOOLEAN NOT NULL DEFAULT FALSE;",
        # Wave 4 evergreen recycling (default off)
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS evergreen BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS evergreen_cooldown_days INTEGER NOT NULL DEFAULT 30;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS evergreen_max_recycles INTEGER NOT NULL DEFAULT 6;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS evergreen_recycle_count INTEGER NOT NULL DEFAULT 0;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS evergreen_last_recycled_at TIMESTAMPTZ;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS evergreen_vary_caption BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS evergreen_source_id INTEGER REFERENCES posts(id) ON DELETE SET NULL;",
        "CREATE INDEX IF NOT EXISTS idx_posts_evergreen ON posts(evergreen) WHERE evergreen;",
        # Item 4: draft age for carousel orphan cleanup (NULL = unknown age)
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ;",
        # Posts approval fields
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS approved BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS error_message TEXT;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS media_urls JSONB NOT NULL DEFAULT '[]'::jsonb;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS publish_started_at TIMESTAMPTZ;",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS generation_key VARCHAR(128);",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_posts_generation_key ON posts(generation_key);",
        # Prevent duplicate platform post id mapping (best-effort; allows multiple NULLs).
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_posts_platform_post_id ON posts(platform_post_id);",
        # Comment reply timestamp
        "ALTER TABLE comments ADD COLUMN IF NOT EXISTS replied_at TIMESTAMPTZ;",
        # Store platform reply id so we can delete/repost replies from the dashboard
        "ALTER TABLE comments ADD COLUMN IF NOT EXISTS platform_reply_id TEXT;",
        # Track comment threads (replies to comments)
        "ALTER TABLE comments ADD COLUMN IF NOT EXISTS parent_comment_id TEXT;",
        # Wave 3B comments inbox + engagement queue
        "ALTER TABLE comments ADD COLUMN IF NOT EXISTS category VARCHAR(50);",
        "ALTER TABLE comments ADD COLUMN IF NOT EXISTS sentiment_label VARCHAR(50);",
        "ALTER TABLE comments ADD COLUMN IF NOT EXISTS classification_confidence DOUBLE PRECISION;",
        "CREATE INDEX IF NOT EXISTS idx_comments_category ON comments(category);",
        "CREATE INDEX IF NOT EXISTS idx_comments_sentiment_label ON comments(sentiment_label);",
        "ALTER TABLE agents ADD COLUMN IF NOT EXISTS auto_reply_rules JSONB NOT NULL DEFAULT '{}'::jsonb;",
        # Agent action logs (rate limiting for replies/likes)
        """
        CREATE TABLE IF NOT EXISTS agent_action_logs (
          id SERIAL PRIMARY KEY,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          action_type VARCHAR(50) NOT NULL,
          target_id TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_agent_action_logs_agent_id ON agent_action_logs(agent_id);",
        "CREATE INDEX IF NOT EXISTS idx_agent_action_logs_type_time ON agent_action_logs(action_type, created_at);",
        "ALTER TABLE agent_action_logs ADD COLUMN IF NOT EXISTS comment_id INTEGER REFERENCES comments(id) ON DELETE SET NULL;",
        "ALTER TABLE agent_action_logs ADD COLUMN IF NOT EXISTS detail JSONB NOT NULL DEFAULT '{}'::jsonb;",
        "CREATE INDEX IF NOT EXISTS idx_agent_action_logs_comment_id ON agent_action_logs(comment_id);",
        # Media assets (images, screenshots, videos)
        """
        CREATE TABLE IF NOT EXISTS media_assets (
          id SERIAL PRIMARY KEY,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          kind VARCHAR(50) NOT NULL,
          provider VARCHAR(50) NOT NULL,
          prompt TEXT NOT NULL,
          storage_url TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_media_assets_agent_id ON media_assets(agent_id);",
        # Topic sources + topics
        """
        CREATE TABLE IF NOT EXISTS topic_sources (
          id SERIAL PRIMARY KEY,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          kind VARCHAR(50) NOT NULL,
          config JSONB NOT NULL DEFAULT '{}'::jsonb,
          enabled BOOLEAN NOT NULL DEFAULT TRUE,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_topic_sources_agent_id ON topic_sources(agent_id);",
        """
        CREATE TABLE IF NOT EXISTS topics (
          id SERIAL PRIMARY KEY,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          source_id INTEGER REFERENCES topic_sources(id) ON DELETE SET NULL,
          title TEXT NOT NULL,
          url TEXT,
          published_at TIMESTAMPTZ,
          status VARCHAR(50) NOT NULL DEFAULT 'new',
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_topics_agent_id ON topics(agent_id);",
        "CREATE INDEX IF NOT EXISTS idx_topics_status ON topics(status);",
        # Drafts + variants (approval workflow)
        """
        CREATE TABLE IF NOT EXISTS drafts (
          id SERIAL PRIMARY KEY,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
          topic TEXT NOT NULL,
          content_type VARCHAR(50) NOT NULL DEFAULT 'text_post',
          status VARCHAR(50) NOT NULL DEFAULT 'pending',
          guardrails_report JSONB NOT NULL DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_drafts_agent_id ON drafts(agent_id);",
        "CREATE INDEX IF NOT EXISTS idx_drafts_status ON drafts(status);",
        """
        CREATE TABLE IF NOT EXISTS draft_variants (
          id SERIAL PRIMARY KEY,
          draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
          variant_index INTEGER NOT NULL DEFAULT 0,
          content TEXT NOT NULL,
          media_url TEXT,
          media_kind VARCHAR(50),
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_draft_variants_draft_id ON draft_variants(draft_id);",
        # Engagement queue (human-in-the-loop)
        """
        CREATE TABLE IF NOT EXISTS engagement_tasks (
          id SERIAL PRIMARY KEY,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          platform VARCHAR(50) NOT NULL DEFAULT 'facebook',
          action_type VARCHAR(50) NOT NULL,
          target_url TEXT NOT NULL,
          target_label VARCHAR(255),
          status VARCHAR(50) NOT NULL DEFAULT 'proposed',
          suggested_text TEXT,
          approved_text TEXT,
          scheduled_at TIMESTAMPTZ,
          approved_at TIMESTAMPTZ,
          completed_at TIMESTAMPTZ,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_engagement_tasks_agent_id ON engagement_tasks(agent_id);",
        "CREATE INDEX IF NOT EXISTS idx_engagement_tasks_user_id ON engagement_tasks(user_id);",
        "CREATE INDEX IF NOT EXISTS idx_engagement_tasks_status ON engagement_tasks(status);",
        "ALTER TABLE engagement_tasks ADD COLUMN IF NOT EXISTS priority INTEGER NOT NULL DEFAULT 1;",
        "ALTER TABLE engagement_tasks ADD COLUMN IF NOT EXISTS attempt_count INTEGER NOT NULL DEFAULT 0;",
        "ALTER TABLE engagement_tasks ADD COLUMN IF NOT EXISTS last_error TEXT;",
        "ALTER TABLE engagement_tasks ADD COLUMN IF NOT EXISTS last_attempt_at TIMESTAMPTZ;",
        "ALTER TABLE engagement_tasks ADD COLUMN IF NOT EXISTS next_retry_at TIMESTAMPTZ;",
        "CREATE INDEX IF NOT EXISTS idx_engagement_tasks_priority ON engagement_tasks(priority);",
        # Phase 1: caption jobs
        """
        CREATE TABLE IF NOT EXISTS caption_jobs (
          id SERIAL PRIMARY KEY,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          agent_id INTEGER REFERENCES agents(id) ON DELETE SET NULL,
          source_path TEXT NOT NULL,
          source_kind VARCHAR(20) NOT NULL DEFAULT 'video',
          status VARCHAR(20) NOT NULL DEFAULT 'pending',
          model VARCHAR(64) NOT NULL DEFAULT 'tiny',
          language VARCHAR(16),
          transcript_json TEXT,
          srt_path TEXT,
          output_path TEXT,
          error TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_caption_jobs_user_id ON caption_jobs(user_id);",
        "CREATE INDEX IF NOT EXISTS idx_caption_jobs_status ON caption_jobs(status);",
        # Proposal 1: background AI-video jobs (mirrors caption_jobs).
        """
        CREATE TABLE IF NOT EXISTS ai_video_jobs (
          id SERIAL PRIMARY KEY,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          agent_id INTEGER REFERENCES agents(id) ON DELETE SET NULL,
          status VARCHAR(20) NOT NULL DEFAULT 'pending',
          progress INTEGER NOT NULL DEFAULT 0,
          provider VARCHAR(32) NOT NULL DEFAULT 'fal',
          video_template VARCHAR(64),
          prompt TEXT,
          source_url TEXT,
          captions_mode VARCHAR(16),
          page_id INTEGER REFERENCES pages(id) ON DELETE SET NULL,
          request_json TEXT,
          result_json TEXT,
          video_path TEXT,
          post_id INTEGER REFERENCES posts(id) ON DELETE SET NULL,
          estimated_cost_usd DOUBLE PRECISION,
          error TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_ai_video_jobs_user_id ON ai_video_jobs(user_id);",
        "CREATE INDEX IF NOT EXISTS idx_ai_video_jobs_status ON ai_video_jobs(status);",
        # Phase 1: orchestrator v2 runs
        """
        CREATE TABLE IF NOT EXISTS orchestrator_runs (
          id SERIAL PRIMARY KEY,
          agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          thread_id VARCHAR(128) NOT NULL UNIQUE,
          status VARCHAR(30) NOT NULL DEFAULT 'pending',
          judge_score DOUBLE PRECISION,
          state_json JSONB NOT NULL DEFAULT '{}'::jsonb,
          error TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_orchestrator_runs_user_id ON orchestrator_runs(user_id);",
        "CREATE INDEX IF NOT EXISTS idx_orchestrator_runs_thread_id ON orchestrator_runs(thread_id);",
        # Live Muse gateway queue (text/image/video model calls)
        """
        CREATE TABLE IF NOT EXISTS gateway_requests (
          id VARCHAR(36) PRIMARY KEY,
          kind VARCHAR(16) NOT NULL DEFAULT 'text',
          status VARCHAR(16) NOT NULL DEFAULT 'pending',
          user_id INTEGER,
          prompt_json JSONB NOT NULL DEFAULT '{}'::jsonb,
          params_json JSONB NOT NULL DEFAULT '{}'::jsonb,
          response_text TEXT,
          media_url TEXT,
          error TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          expires_at TIMESTAMPTZ,
          claimed_at TIMESTAMPTZ,
          completed_at TIMESTAMPTZ
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_gateway_requests_status ON gateway_requests(status);",
        "CREATE INDEX IF NOT EXISTS idx_gateway_requests_kind ON gateway_requests(kind);",
        # Durable media bytes (MEDIA_STORAGE=db): Render disk is ephemeral,
        # Neon Postgres persists. Caps enforced in storage/db.py.
        """
        CREATE TABLE IF NOT EXISTS media_blobs (
          id SERIAL PRIMARY KEY,
          key VARCHAR(1024) NOT NULL UNIQUE,
          owner_user_id INTEGER,
          content_type VARCHAR(255) NOT NULL DEFAULT 'application/octet-stream',
          size_bytes BIGINT NOT NULL,
          sha256 VARCHAR(64) NOT NULL,
          data BYTEA NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_media_blobs_owner ON media_blobs(owner_user_id);",
        "CREATE INDEX IF NOT EXISTS idx_media_blobs_sha256 ON media_blobs(sha256);",
    ]

    with engine.begin() as conn:
        # Serialize schema upgrades, including first-run create_all, across deployment runners.
        conn.execute(text("SELECT pg_advisory_xact_lock(1942194107)"))
        Base.metadata.create_all(bind=conn)
        upgrade(conn)
        for stmt in stmts:
            conn.execute(text(stmt))

        # Safety: never allow empty-content posts to be enqueued/published.
        try:
            conn.execute(
                text(
                    "UPDATE posts SET post_status='failed' "
                    "WHERE (content IS NULL OR BTRIM(content)='') AND post_status IN ('queued','scheduled');"
                )
            )
        except Exception:
            pass
        # Multi-page agents: backfill the M2M selection from the legacy
        # primary page (idempotent; primary is always selected).
        try:
            conn.execute(
                text(
                    "INSERT INTO agent_pages (agent_id, page_id) "
                    "SELECT a.id, a.page_id FROM agents a "
                    "WHERE a.page_id IS NOT NULL AND NOT EXISTS ("
                    "  SELECT 1 FROM agent_pages ap "
                    "  WHERE ap.agent_id = a.id AND ap.page_id = a.page_id) "
                    "ON CONFLICT DO NOTHING;"
                )
            )
        except Exception:
            pass
        record_versions(conn)



if __name__ == "__main__":
    run_migrations()
