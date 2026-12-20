import { ActionButton } from "@/components/ActionButton";
import { MetricLineChart } from "@/components/MetricLineChart";
import { StatCard } from "@/components/StatCard";
import { TopBar } from "@/components/TopBar";
import { apiGetJson } from "@/lib/server-api";
import { TopCommentsClient } from "./TopCommentsClient";
import { OnboardingChecklist } from "@/components/OnboardingChecklist";
import { NeedsAttention } from "@/components/NeedsAttention";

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
  const data = await apiGetJson<Overview>(`/dashboard/overview?user_id=${userId}&days=30`).catch(
    () => null,
  );

  const followerPoints =
    data?.follower_growth?.map((p) => ({
      x: p.day,
      y: p.fan_count,
    })) ?? [];

  const pagesConnected = data?.pages_connected ?? 0;
  const activeAgents = data?.active_agents ?? 0;

  return (
    <div className="space-y-4 sm:space-y-7">
      <TopBar
        title="Dashboard"
        right={
          <div className="grid w-full grid-cols-1 gap-2 min-[480px]:grid-cols-3 sm:flex sm:w-auto sm:flex-wrap sm:items-start sm:justify-end [&_button]:w-full sm:[&_button]:w-auto">
            <ActionButton label="Refresh analytics" endpoint="/analytics/tick" disabled={pagesConnected === 0} disabledReason={pagesConnected === 0 ? "Connect a Page first" : undefined} />
            <ActionButton label="Run scheduler now" endpoint="/scheduler/tick" disabled={activeAgents === 0} disabledReason={activeAgents === 0 ? "Create an agent first" : undefined} />
            <ActionButton label="Run all agents" endpoint="/orchestrator/tick" disabled={activeAgents === 0} disabledReason={activeAgents === 0 ? "Create an agent first" : undefined} />
          </div>
        }
      />

      {!data ? <div role="alert" className="rounded-xl border border-rose-300/30 bg-rose-300/10 p-4 text-sm text-danger">Dashboard data could not be loaded. Check your connection and refresh — until then, treat the numbers below as unknown, not zero.</div> : null}

      <OnboardingChecklist />

      {data ? (
        <NeedsAttention
          pendingApprovals={data.pending_post_approvals}
          pendingComments={data.pending_comments}
          hasPagesOrAgents={pagesConnected > 0 || activeAgents > 0}
        />
      ) : null}

      <section className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <StatCard
          label="Total pages connected"
          value={data?.pages_connected ?? "-"}
          note="Facebook first, more platforms soon"
          accent="amber"
        />
        <StatCard
          label="Active agents"
          value={data?.active_agents ?? "-"}
          note="“Run all agents” starts every active agent right away"
          accent="mint"
        />
        <StatCard
          label="Approvals pending"
          value={data?.pending_post_approvals ?? "-"}
          note={`${data?.scheduled_posts_upcoming ?? 0} approved scheduled`}
          accent="amber"
        />
        <StatCard
          label="Topics available"
          value={data?.topics_new ?? "-"}
          note={`${data?.topic_sources ?? 0} sources connected`}
          accent="rose"
        />
      </section>

      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <MetricLineChart title={data?.followers_series?.length ? "Page followers" : "Page likes"} points={data?.followers_series?.length ? data.followers_series.map(point => ({ x: point.day, y: point.followers_count })) : followerPoints} emptyText={pagesConnected === 0 ? "Connect a Facebook Page to start tracking follower growth here." : undefined} emptyHref={pagesConnected === 0 ? "/pages/connect" : undefined} emptyLabel={pagesConnected === 0 ? "Connect a Page" : undefined} />
        </div>
        <div className="rounded-2xl border border-stroke bg-surface p-5">
          <div className="text-sm text-muted">How it runs</div>
          <div className="mt-3 space-y-3 text-sm text-foreground/70">
            <div className="rounded-xl border border-stroke bg-inset p-3">
              Scheduler: prepares upcoming posts and publishes each one when its time comes.
            </div>
            <div className="rounded-xl border border-stroke bg-inset p-3">
              Comments: new comments are collected and sorted every 2 minutes, and answered when auto-reply is on.
            </div>
            <div className="rounded-xl border border-stroke bg-inset p-3">
              Engagement: likes and pins that help good comments get seen.
            </div>
          </div>
          <div className="mt-4 text-xs text-muted">
            No follower numbers yet? Connect a Facebook Page, publish a few posts, then refresh the numbers.
          </div>
        </div>
      </section>

      <TopCommentsClient userId={userId} />
    </div>
  );
}
