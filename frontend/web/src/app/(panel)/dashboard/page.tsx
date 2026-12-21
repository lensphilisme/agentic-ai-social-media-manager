import Link from "next/link";
import { apiGetJson } from "@/lib/server-api";
import { cleanRows, droppedNote, isRec, numOrNull, str } from "@/lib/api-shape";
import { TopCommentsClient } from "./TopCommentsClient";
import { DashboardChrome } from "./DashboardChrome";
import { OnboardingChecklist } from "@/components/OnboardingChecklist";
import { NeedsAttention } from "@/components/NeedsAttention";
import { QuotaBar } from "@/components/QuotaBar";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Dashboard · Agentic Panel" };

type Overview = {
  user_id: number;
  pages_connected: number;
  active_agents: number;
  total_posts: number;
  scheduled_posts_upcoming: number;
  posts_published_today: number;
  comments_replied_today: number;
  total_comments_replied: number;
  pending_comments: number;
  topic_sources: number;
  topics_new: number;
  pending_post_approvals: number;
  pending_drafts: number;
  follower_growth: { day: string; fan_count: number }[];
  followers_series?: { day: string; followers_count: number }[];
};

export default async function DashboardPage() {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const raw: unknown = await apiGetJson(
    `/dashboard/overview?user_id=${userId}&days=30`).catch(() => null);
  // Wave 69: whole overview wrong shape = the existing load-error
  // banner (loaded=false) instead of `.map` on a string / objects
  // rendered as stat values. Bad series points drop + count.
  const data: Overview | null = isRec(raw) ? {
    user_id: numOrNull(raw.user_id) ?? userId,
    pages_connected: numOrNull(raw.pages_connected) ?? 0,
    active_agents: numOrNull(raw.active_agents) ?? 0,
    total_posts: numOrNull(raw.total_posts) ?? 0,
    scheduled_posts_upcoming: numOrNull(raw.scheduled_posts_upcoming) ?? 0,
    posts_published_today: numOrNull(raw.posts_published_today) ?? 0,
    comments_replied_today: numOrNull(raw.comments_replied_today) ?? 0,
    total_comments_replied: numOrNull(raw.total_comments_replied) ?? 0,
    pending_comments: numOrNull(raw.pending_comments) ?? 0,
    topic_sources: numOrNull(raw.topic_sources) ?? 0,
    topics_new: numOrNull(raw.topics_new) ?? 0,
    pending_post_approvals: numOrNull(raw.pending_post_approvals) ?? 0,
    pending_drafts: numOrNull(raw.pending_drafts) ?? 0,
    follower_growth: [],
    followers_series: [],
  } : null;
  const cleanSeries = (value: unknown, countKey: string) =>
    cleanRows(value, (row) => {
      const day = str(row.day, "", 30);
      const count = numOrNull(row[countKey]);
      return day && count !== null ? { day, count } : null;
    }, (row, index) => `${row.day}-${index}`);
  const growth = data ? cleanSeries(raw && isRec(raw) ? raw.follower_growth : null, "fan_count")
    : { rows: [], dropped: 0 };
  const series = data ? cleanSeries(raw && isRec(raw) ? raw.followers_series : null, "followers_count")
    : { rows: [], dropped: 0 };
  const dropped = growth.dropped + series.dropped;

  const followerPoints = growth.rows.map((p) => ({ x: p.day, y: p.count }));

  const pagesConnected = data?.pages_connected ?? 0;
  const activeAgents = data?.active_agents ?? 0;

  // Wave 55: all dashboard words render in DashboardChrome (client,
  // UI-language aware); the widgets below keep their English bodies
  // for now and ride along as slots in their original order.
  return (
    <DashboardChrome
      loaded={Boolean(data)}
      pagesConnected={pagesConnected}
      activeAgents={activeAgents}
      pagesValue={data?.pages_connected ?? null}
      agentsValue={data?.active_agents ?? null}
      pendingApprovals={data?.pending_post_approvals ?? null}
      scheduledUpcoming={data?.scheduled_posts_upcoming ?? 0}
      topicsNew={data?.topics_new ?? null}
      topicSources={data?.topic_sources ?? 0}
      hasFollowersSeries={series.rows.length > 0}
      points={series.rows.length ? series.rows.map((point) => ({ x: point.day, y: point.count })) : followerPoints}
      middle={
        <>
          {dropped > 0 ? (
            <p role="alert" className="panel text-sm text-warning">
              {droppedNote(dropped, "growth record")}{" "}
              <Link className="underline" href="/dashboard">Try again</Link>
            </p>
          ) : null}
          <OnboardingChecklist />
          {data ? (
            <NeedsAttention
              pendingApprovals={data.pending_post_approvals}
              pendingComments={data.pending_comments}
              hasPagesOrAgents={pagesConnected > 0 || activeAgents > 0}
            />
          ) : null}
          <QuotaBar />
        </>
      }
      bottom={<TopCommentsClient userId={userId} />}
    />
  );
}
