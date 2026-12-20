import { MetricLineChart } from "@/components/MetricLineChart";
import { PacingGroups, type PacingGroup } from "@/components/PacingGroups";
import { SectionTabs } from "@/components/SectionTabs";
import { TopBar } from "@/components/TopBar";
import { EmptyState } from "@/components/EmptyState";
import { apiGetJson } from "@/lib/server-api";
import { formatWhen, DEFAULT_TIMEZONE } from "@/lib/display-time";
import { ABTestsClient, type ABTest } from "./ABTestsClient";
import { AnalyticsFilters } from "./AnalyticsFilters";
import { WeeklyReport } from "@/components/WeeklyReport";

type AnalyticsSearch = {
  tab?: string; agent_id?: string; page_id?: string;
  date_from?: string; date_to?: string; post_id?: string;
};

export default async function AnalyticsPage({ searchParams }: { searchParams: Promise<AnalyticsSearch> }) {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const params = await searchParams;
  const dateOk = (v?: string) => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "");
  const idOk = (v?: string) => (v && /^\d+$/.test(v) ? v : "");
  const filters = {
    agent_id: idOk(params.agent_id), page_id: idOk(params.page_id),
    date_from: dateOk(params.date_from), date_to: dateOk(params.date_to),
  };
  const selectedPostId = idOk(params.post_id);
  const activeTab = ["overview", "weekly", "engagement", "top-posts", "best-time", "learning"].includes(params.tab || "")
    ? (params.tab as string) : "overview";
  const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString();
  const withQs = (path: string, extra = "") =>
    `${path}${qs || extra ? `?${[qs, extra].filter(Boolean).join("&")}` : ""}`;
  const rangeDays = filters.date_from && filters.date_to
    ? Math.min(365, Math.max(1, Math.round(
        (Date.parse(filters.date_to) - Date.parse(filters.date_from)) / 86400000) + 1))
    : 30;
  const postHref = (postId: number) => {
    const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
    q.set("tab", "top-posts"); q.set("post_id", String(postId));
    return `/analytics?${q.toString()}`;
  };

  type Overview = {
    timezone?: string;
    follower_growth: { day: string; fan_count: number }[];
    followers_series?: { day: string; followers_count: number }[];
  };
  type EngagementSeries = {
    series: {
      post_id: number;
      platform_post_id: string | null;
      published_time: string | null;
      content_type: string;
      engagement_points: number;
      engagement_rate: number;
      impressions: number;
      measured?: boolean;
      likes?: number;
      comments?: number;
      shares?: number;
    }[];
  };
  type TopPosts = {
    posts: {
      post_id: number;
      platform_post_id: string | null;
      published_time: string | null;
      content_type: string;
      engagement_points: number;
      engagement_rate: number;
      snippet?: string;
      template_key?: string | null;
      impressions?: number;
      likes?: number;
      comments?: number;
      shares?: number;
      measured?: boolean;
      measured_at?: string | null;
      stale?: boolean;
      freshness_label?: string;
    }[];
  };
  type BestTypes = {
    buckets: { content_type: string; avg_engagement_points: number | null; posts: number; posts_measured?: number }[];
  };

  type ABPerformance = {
    templates: {
      template_key: string;
      kind: string;
      posts: number;
      unique_posts?: number;
      mean_engagement_rate: number;
      status: string;
    }[];
    niches: { niche: string; posts: number; tests: number; templates: string[] }[];
  };
  type ABTests = { tests: ABTest[] };
  type AgentOption = { id: number; name: string; niche?: string };
  type PageOption = { id: number; page_name: string | null; platform: string };
  type BestTime = {
    sufficient: boolean; reason: string | null; timezone: string;
    posts_analyzed: number; min_posts_needed: number;
    suggestions: { weekday_label: string; hour: number; posts: number;
      avg_engagement_points: number | null; avg_engagement_rate: number | null;
      vs_overall_pct: number | null }[];
    by_weekday: { label: string; posts: number; avg_engagement_points: number | null }[];
    by_hour: { hour: number; posts: number; avg_engagement_points: number | null }[];
  };
  type TemplatePerf = { templates: { template_key: string; posts: number; agents: number;
    avg_engagement_points: number | null; avg_engagement_rate: number | null;
    total_impressions: number }[] };
  type PostInsights = {
    post: { post_id: number; snippet?: string; content_type: string;
      template_key: string | null; published_time: string | null;
      agent_name: string | null; page_name: string | null; measured: boolean;
      measured_at?: string | null; stale?: boolean; freshness_label?: string;
      likes: number; comments: number; shares: number; impressions: number;
      engagement_points: number; engagement_rate: number };
    history: { timestamp: string | null; likes: number; comments: number;
      shares: number; impressions: number; engagement_points: number;
      engagement_rate: number }[];
    agent_average: { posts: number; avg_engagement_points: number | null;
      avg_engagement_rate: number | null; avg_impressions: number | null };
    vs_agent_average: { engagement_points_delta_pct: number | null;
      engagement_rate_delta_pct: number | null; impressions_delta_pct: number | null };
    template_performance: { template_key: string; posts: number;
      avg_engagement_points: number | null; rank_by_points: number | null } | null;
  };
  // Pacing shape is owned by the pacing worker (GET /pacing); render
  // whatever it returns read-only, and degrade to "no data yet" if the
  // endpoint is not live yet.
  type PacingData = unknown;

  // MVP: follower growth uses the first page for the user (same as dashboard overview).
  const results = await Promise.allSettled([
    apiGetJson<Overview>(`/dashboard/overview?user_id=${userId}&days=${rangeDays}`),
    apiGetJson<EngagementSeries>(withQs("/analytics/engagement-rate", "limit=60")),
    apiGetJson<TopPosts>(withQs("/analytics/top-posts", "limit=25")),
    apiGetJson<BestTypes>(withQs("/analytics/best-content-type", `days=${rangeDays}`)),
    apiGetJson<ABPerformance>(filters.agent_id ? `/ab/performance?agent_id=${filters.agent_id}` : "/ab/performance"),
    apiGetJson<ABTests>(filters.agent_id ? `/ab/tests?agent_id=${filters.agent_id}` : "/ab/tests"),
    apiGetJson<PacingData>("/pacing"),
    apiGetJson<AgentOption[]>(`/agents?user_id=${userId}`),
    apiGetJson<PageOption[]>(`/pages?user_id=${userId}`),
    apiGetJson<BestTime>(withQs("/analytics/best-time")),
    apiGetJson<TemplatePerf>(withQs("/analytics/template-performance")),
    selectedPostId
      ? apiGetJson<PostInsights>(`/analytics/posts/${selectedPostId}/insights`)
      : Promise.reject(new Error("no post selected")),
    filters.page_id
      ? apiGetJson<Overview>(`/analytics/follower-growth?page_id=${filters.page_id}&days=${rangeDays}`)
      : Promise.reject(new Error("no page selected")),
  ]);
  // Learning-loop fetches (indices 4-6) fail soft: /pacing may not be
  // live yet and A/B data is empty until real metrics arrive, so only
  // the core analytics feeds count toward the alert banner.
  const failed = results.slice(0, 4).some((result) => result.status === "rejected");
  const overviewFailed = results[0].status === "rejected";
  const engagementFailed = results[1].status === "rejected";
  const topPostsFailed = results[2].status === "rejected";
  const bestTypesFailed = results[3].status === "rejected";
  const sectionError = (what: string) => (
    <div role="alert" className="rounded-xl border border-rose-300/30 bg-rose-300/10 p-4 text-sm text-danger">
      {what} could not be loaded. This is a loading problem, not missing data — refresh in a moment.
    </div>
  );
  const overview = results[0].status === "fulfilled" ? results[0].value : null;
  const engagement = results[1].status === "fulfilled" ? results[1].value : { series: [] };
  const topPosts = results[2].status === "fulfilled" ? results[2].value : { posts: [] };
  const bestTypes = results[3].status === "fulfilled" ? results[3].value : { buckets: [] };
  const abPerformance =
    results[4].status === "fulfilled" ? results[4].value : { templates: [], niches: [] };
  const abTests = results[5].status === "fulfilled" ? results[5].value : { tests: [] };
  const pacingData = results[6].status === "fulfilled" ? results[6].value : null;
  const agentOptions = results[7].status === "fulfilled" ? results[7].value : [];
  const pageOptions = results[8].status === "fulfilled" ? results[8].value : [];
  const bestTime = results[9].status === "fulfilled" ? results[9].value : null;
  const bestTimeFailed = results[9].status === "rejected";
  const templatePerf = results[10].status === "fulfilled" ? results[10].value : { templates: [] };
  const postInsights = selectedPostId && results[11].status === "fulfilled" ? results[11].value : null;
  const postInsightsFailed = Boolean(selectedPostId) && results[11].status === "rejected";
  const pageFollowers = filters.page_id && results[12].status === "fulfilled" ? results[12].value : null;
  const hourLabel = (hour: number) =>
    hour === 0 ? "12 AM" : hour < 12 ? `${hour} AM` : hour === 12 ? "12 PM" : `${hour - 12} PM`;
  const deltaLabel = (value: number | null) =>
    value == null ? "no comparison yet" : `${value >= 0 ? "+" : ""}${value.toFixed(0)}% vs agent average`;

  const followerSource = pageFollowers ?? overview;
  const followerSeries =
    followerSource?.follower_growth?.map((p) => ({ x: p.day, y: p.fan_count })) ?? [];
  const followersSeries = followerSource?.followers_series?.length
    ? followerSource.followers_series.map((point) => ({ x: point.day, y: point.followers_count }))
    : null;

  const allPublished = (engagement?.series || []).filter((x) => Boolean(x.published_time));
  // Charts and totals use measured posts only — an unmeasured post is
  // not a zero-engagement post.
  const er = allPublished.filter((x) => x.measured !== false).slice().reverse();
  const unmeasuredCount = allPublished.length - er.length;

  const engagementRateSeries = er.map((p) => ({
    x: p.published_time as string,
    y: Number(p.engagement_rate || 0) * 100,
  }));
  const impressionsSeries = er.map((p) => ({
    x: p.published_time as string,
    y: Number(p.impressions || 0),
  }));


  // Pacing (read-only): the pacing worker owns GET /pacing and its
  // shape, so normalise tolerantly — an array of per-niche entries, an
  // object holding such an array, or a flat key/value object. Grouped
  // one group per niche (or per top-level key) so the card renders as
  // collapsed groups instead of one long row per key; every key/value
  // stays visible once its group is expanded.
  const fmtPacingValue = (v: unknown): string =>
    typeof v === "object" ? JSON.stringify(v) : String(v);
  const pacingGroups = (data: unknown): PacingGroup[] => {
    if (data == null) return [];
    if (Array.isArray(data)) {
      return data.map((item, i) => {
        if (item != null && typeof item === "object") {
          const rec = item as Record<string, unknown>;
          const label = String(rec.niche ?? rec.agent_id ?? rec.id ?? `Entry ${i + 1}`);
          const entries = Object.entries(rec)
            .filter(([k]) => !["niche", "agent_id", "id"].includes(k))
            .map(([key, v]) => ({ key, value: fmtPacingValue(v) }));
          return { label, entries: entries.length ? entries : [{ key: "value", value: "—" }] };
        }
        return { label: `Entry ${i + 1}`, entries: [{ key: "value", value: String(item) }] };
      });
    }
    if (typeof data === "object") {
      const rec = data as Record<string, unknown>;
      for (const key of ["parameters", "pacing", "rules", "entries", "niches"]) {
        if (Array.isArray(rec[key])) return pacingGroups(rec[key]);
      }
      return Object.entries(rec).map(([k, v]) => {
        if (v != null && typeof v === "object" && !Array.isArray(v)) {
          return {
            label: k,
            entries: Object.entries(v as Record<string, unknown>).map(([key, val]) => ({
              key,
              value: fmtPacingValue(val),
            })),
          };
        }
        return { label: k, entries: [{ key: "value", value: fmtPacingValue(v) }] };
      });
    }
    return [{ label: "pacing", entries: [{ key: "value", value: String(data) }] }];
  };
  const pacingDisplayGroups = pacingGroups(pacingData);
  const accountTimezone = overview?.timezone || DEFAULT_TIMEZONE;
  const totalLikes = er.reduce((sum, p) => sum + Number(p.likes || 0), 0);
  const totalComments = er.reduce((sum, p) => sum + Number(p.comments || 0), 0);

  return (
    <div className="space-y-7">
      <TopBar title="Analytics" />
      {failed ? <div role="alert" className="rounded-xl border border-rose-300/30 bg-rose-300/10 p-4 text-sm text-danger">Some numbers could not be loaded. Refresh in a moment — your data is not lost.</div> : null}

      {/* One section at a time: the page used to stack Overview / Engagement /
          Top posts / Learning loop into one long scroll behind a sticky anchor
          nav. Tabs keep each dashboard section one focused screen; the
          server-side fetches above are untouched and every section is passed
          in as tab content. */}
      <AnalyticsFilters filters={filters} activeTab={activeTab} agentOptions={agentOptions} pageOptions={pageOptions} />

      <SectionTabs
        defaultTab={activeTab}
        urlTabParam="tab"
        tabs={[
          {
            id: "overview",
            label: "Overview",
            content: (
      <section id="overview" className="grid scroll-mt-20 grid-cols-1 gap-4 lg:grid-cols-3">
        {overviewFailed || (filters.page_id && !pageFollowers) ? <div className="lg:col-span-3">{sectionError("Follower numbers for the selected page")}</div> : null}
        <div className="lg:col-span-2">
          <MetricLineChart title={followersSeries ? "Page followers" : "Page likes"} points={followersSeries ?? followerSeries} />
        </div>
        <div className="flex h-full flex-col rounded-2xl border border-stroke bg-surface p-5">
          <div className="text-sm text-muted">Best Content Type</div>
          <div className="mt-4 space-y-2">
            {(bestTypes?.buckets || []).slice(0, 6).map((b) => (
              <div
                key={b.content_type}
                className="flex items-center justify-between rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground/75"
              >
                <span className="font-medium text-foreground/85">{b.content_type}</span>
                <span className="text-xs text-muted-2">
                  {b.avg_engagement_points == null
                    ? `not measured yet · ${b.posts} posts`
                    : `average ${b.avg_engagement_points.toFixed(1)} points · ${b.posts_measured ?? b.posts} of ${b.posts} posts measured`}
                </span>
              </div>
            ))}
            {bestTypesFailed ? sectionError("Best content type") : (bestTypes?.buckets || []).length === 0 ? (
              <EmptyState compact icon="chart" title="No data yet" message="Publish a few posts, then refresh the numbers from the Dashboard." ctaHref="/dashboard" ctaLabel="Go to Dashboard" />
            ) : null}
          </div>
        </div>
      </section>
            ),
          },
          {
            id: "weekly",
            label: "Weekly report",
            content: <WeeklyReport />,
          },
          {
            id: "engagement",
            label: "Engagement",
            content: (
      <section id="engagement" className="grid scroll-mt-20 grid-cols-1 gap-4 lg:grid-cols-2">
        {engagementFailed ? <div className="lg:col-span-2">{sectionError("Engagement numbers")}</div> : (
          <div className="rounded-2xl border border-stroke bg-surface p-5 text-sm text-muted lg:col-span-2">
{er.length ? (<>
            Latest {er.length} measured post{er.length === 1 ? "" : "s"}: <span className="font-medium text-foreground">{totalLikes} likes</span> and{" "}
            <span className="font-medium text-foreground">{totalComments} comments</span> in total.
            Likes and comments are counted even when view counts are unavailable.
            {unmeasuredCount ? ` ${unmeasuredCount} published post${unmeasuredCount === 1 ? " is" : "s are"} not measured yet and ${unmeasuredCount === 1 ? "is" : "are"} left out, not counted as zero.` : ""}
            </>) : "No measured posts yet — publish, then refresh analytics from the Dashboard. Unmeasured posts are never shown as zero engagement."}
          </div>
        )}
        <MetricLineChart
          title="Engagement rate"
          subtitle="Share of viewers who reacted, per post (up to 60, using the filters above)"
          points={engagementRateSeries}
          formatY={(y) => `${y.toFixed(2)}%`}
        />
        <MetricLineChart
          title="Post views"
          subtitle="Views per post (up to 60, using the filters above); posts without a view count still keep their likes and comments above"
          points={impressionsSeries}
        />
      </section>
            ),
          },
          {
            id: "top-posts",
            label: "Top posts",
            content: (
      <section id="top-posts" className="scroll-mt-20 space-y-4">
        {postInsightsFailed ? sectionError("That post's insights") : null}
        {postInsights ? (
          <div className="rounded-2xl border border-stroke bg-surface p-5" aria-label="Post insights">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="min-w-0 break-words text-base font-semibold text-foreground">
                Post {postInsights.post.post_id} insights
              </h2>
              <span className="text-xs text-muted-2">
                {postInsights.post.agent_name || "Agent"}
                {postInsights.post.page_name ? ` · ${postInsights.post.page_name}` : ""}
                {postInsights.post.published_time
                  ? ` · ${formatWhen(postInsights.post.published_time, accountTimezone)}` : ""}
              </span>
            </div>
            {postInsights.post.snippet ? (
              <p className="mt-2 break-words text-sm text-muted">“{postInsights.post.snippet}”</p>
            ) : null}
            {!postInsights.post.measured ? (
              <p className="mt-3 text-sm text-muted">
                Not measured yet — refresh analytics from the Dashboard,
                then check back. Nothing here is estimated.
              </p>
            ) : (
              <>
                <dl className="mt-4 grid grid-cols-2 gap-3 text-sm lg:grid-cols-4">
                  {[
                    ["Engagement points", `${postInsights.post.engagement_points}`,
                      deltaLabel(postInsights.vs_agent_average.engagement_points_delta_pct)],
                    ["Viewers who reacted",
                      postInsights.post.impressions
                        ? `${(postInsights.post.engagement_rate * 100).toFixed(2)}%` : "no view count",
                      deltaLabel(postInsights.vs_agent_average.engagement_rate_delta_pct)],
                    ["Views", `${postInsights.post.impressions}`,
                      deltaLabel(postInsights.vs_agent_average.impressions_delta_pct)],
                    ["Likes · comments · shares",
                      `${postInsights.post.likes} · ${postInsights.post.comments} · ${postInsights.post.shares}`,
                      postInsights.agent_average.posts
                        ? `agent average over ${postInsights.agent_average.posts} other measured post(s)`
                        : "no other measured posts for this agent yet"],
                  ].map(([label, value, note]) => (
                    <div key={label} className="min-w-0 rounded-xl border border-stroke bg-inset p-3">
                      <dt className="text-xs text-muted-2">{label}</dt>
                      <dd className="mt-1 break-words font-medium text-foreground">{value}</dd>
                      <dd className="mt-1 text-xs text-muted">{note}</dd>
                    </div>
                  ))}
                </dl>
                {postInsights.template_performance ? (
                  <p className="mt-3 text-sm text-muted">
                    Template <span className="font-mono text-foreground">{postInsights.template_performance.template_key}</span>:
                    {" "}{postInsights.template_performance.posts} measured post(s) averaging{" "}
                    {postInsights.template_performance.avg_engagement_points?.toFixed(1) ?? "—"} points
                    {postInsights.template_performance.rank_by_points
                      ? `; this post ranks #${postInsights.template_performance.rank_by_points} of them.` : "."}
                  </p>
                ) : (
                  <p className="mt-3 text-sm text-muted">This post has no template recorded, so there is no template comparison for it.</p>
                )}
                {postInsights.post.stale && postInsights.post.measured_at ? (
                  <p className="mt-3 text-sm text-muted">
                    These numbers were last checked {formatWhen(postInsights.post.measured_at, accountTimezone)} — refresh for current numbers.
                  </p>
                ) : postInsights.post.measured_at ? (
                  <p className="mt-3 text-xs text-muted-2">Measured {formatWhen(postInsights.post.measured_at, accountTimezone)}.</p>
                ) : null}
                <h3 className="mt-5 text-sm font-medium text-foreground/80">How its numbers grew</h3>
                {postInsights.history.length === 0 ? (
                  <p className="mt-2 text-sm text-muted">No measurement history yet. Refresh the numbers from the Dashboard after publishing, and each check will be recorded here.</p>
                ) : (
                  <ul className="mt-2 divide-y divide-stroke text-sm">
                    {postInsights.history.map((h, i) => (
                      <li key={`${h.timestamp}-${i}`} className="flex flex-wrap justify-between gap-2 py-2 text-muted">
                        <span>{h.timestamp ? formatWhen(h.timestamp, accountTimezone) : "Measurement"}</span>
                        <span>{h.engagement_points} points · {h.likes} likes · {h.comments} comments · {h.shares} shares · {h.impressions} views</span>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </div>
        ) : null}
        <div className="rounded-2xl border border-stroke bg-surface">
        <div className="border-b border-stroke px-5 py-4 text-sm text-foreground/70">
          Top performing posts — tap “View insights” on any post for its full history.
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-[980px] w-full text-left text-sm">
            <thead className="text-xs text-muted-2">
              <tr>
                <th className="px-5 py-3 font-medium">Post</th>
                <th className="px-5 py-3 font-medium">Type</th>
                <th className="px-5 py-3 font-medium">Engagement</th>
                <th className="px-5 py-3 font-medium">Published</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stroke">
              {(topPosts?.posts || []).slice(0, 25).map((p) => (
                <tr key={p.post_id} className="text-foreground/80">
                  <td data-label="Post" className="px-5 py-4">
                    <div className="font-medium text-foreground">Post {p.post_id}</div>
                    {p.snippet ? <div className="mt-1 break-words text-xs text-muted">“{p.snippet}”</div> : null}
                    <div className="mt-1 font-mono text-xs text-muted-2">
                      {p.platform_post_id || "-"}
                    </div>
                    <a href={postHref(p.post_id)} className="action mt-2"
                      aria-label={`View insights for post ${p.post_id}`}>View insights</a>
                  </td>
                  <td data-label="Type" className="px-5 py-4 text-xs text-muted">
                    {p.content_type}
                    {p.template_key ? <span className="mt-1 block break-words font-mono">{p.template_key}</span> : null}
                  </td>
                  <td data-label="Engagement" className="px-5 py-4 text-xs text-muted">
                    {p.measured === false ? (
                      <span>Not measured yet</span>
                    ) : (
                      <>
                        {p.engagement_points} points · {p.impressions ? `${(Number(p.engagement_rate || 0) * 100).toFixed(2)}% of viewers reacted` : "no view count"}
                        {p.stale && p.measured_at ? (
                          <span className="mt-1 block">Last checked {formatWhen(p.measured_at, accountTimezone)} — refresh for current numbers</span>
                        ) : null}
                      </>
                    )}
                  </td>
                  <td data-label="Published" className="px-5 py-4 text-xs text-muted">
                    {p.published_time ? formatWhen(p.published_time, accountTimezone) : "-"}
                  </td>
                </tr>
              ))}
              {(topPosts?.posts || []).length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-6">
                    {topPostsFailed ? sectionError("Top posts") : (
                      <EmptyState compact icon="chart" title="No post analytics yet" message="Publish a few posts, then refresh the numbers from the Dashboard." ctaHref="/dashboard" ctaLabel="Go to Dashboard" />
                    )}
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        </div>
      </section>

            ),
          },
          {
            id: "best-time",
            label: "Best time to post",
            content: (
      <section id="best-time" className="scroll-mt-20 space-y-4">
        {bestTimeFailed ? sectionError("Best time to post") : null}
        <div className="rounded-2xl border border-stroke bg-surface p-5">
          <h2 className="text-lg font-semibold text-foreground">Best time to post</h2>
          <p className="mt-1 text-sm text-muted">
            Worked out only from your own measured posts
            {bestTime ? ` (${bestTime.posts_analyzed} analysed, times in ${bestTime.timezone})` : ""}.
            No generic “best time” advice is mixed in.
          </p>
          {bestTime && !bestTime.sufficient ? (
            <div className="mt-4">
              <EmptyState compact icon="chart" title="Not enough data yet"
                message={bestTime.reason || "Publish more posts and refresh analytics, then check back."} />
            </div>
          ) : null}
          {bestTime?.sufficient ? (
            <ol className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
              {bestTime.suggestions.map((slot, i) => (
                <li key={`${slot.weekday_label}-${slot.hour}`}
                  className="min-w-0 rounded-xl border border-stroke bg-inset p-4">
                  <div className="text-xs font-medium uppercase tracking-wide text-muted-2">
                    {i === 0 ? "Best slot" : `Also strong · #${i + 1}`}
                  </div>
                  <div className="mt-1 text-lg font-semibold text-foreground">
                    {slot.weekday_label} around {hourLabel(slot.hour)}
                  </div>
                  <div className="mt-1 text-sm text-muted">
                    {slot.posts} measured posts · average {slot.avg_engagement_points?.toFixed(1) ?? "—"} points
                    {slot.vs_overall_pct != null
                      ? ` (${slot.vs_overall_pct >= 0 ? "+" : ""}${slot.vs_overall_pct.toFixed(0)}% vs your overall average)` : ""}
                    {slot.avg_engagement_rate != null
                      ? ` · ${(slot.avg_engagement_rate * 100).toFixed(2)}% of viewers reacted` : ""}
                  </div>
                </li>
              ))}
            </ol>
          ) : null}
        </div>
        {bestTime && (bestTime.by_weekday.length > 0 || bestTime.by_hour.length > 0) ? (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {[
              { title: "Average by weekday", rows: bestTime.by_weekday.map((r) => ({
                  label: r.label, posts: r.posts, avg: r.avg_engagement_points })) },
              { title: "Average by hour", rows: bestTime.by_hour.map((r) => ({
                  label: hourLabel(r.hour), posts: r.posts, avg: r.avg_engagement_points })) },
            ].map((group) => (
              <div key={group.title} className="rounded-2xl border border-stroke bg-surface p-5">
                <h3 className="text-sm font-medium text-foreground/80">{group.title}</h3>
                <ul className="mt-3 divide-y divide-stroke text-sm">
                  {group.rows.map((r) => (
                    <li key={r.label} className="flex flex-wrap justify-between gap-2 py-2 text-muted">
                      <span className="text-foreground/85">{r.label}</span>
                      <span>{r.posts} post{r.posts === 1 ? "" : "s"} · average {r.avg?.toFixed(1) ?? "—"} points</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ) : null}
      </section>
            ),
          },
          {
            id: "learning",
            label: "What is working",
            content: (
      /* Learning loop (P3): A/B template selection by measured performance.
         Every number comes from GET /ab/performance and GET /ab/tests;
         empty states say so — nothing here is invented. Pacing is
         read-only display from GET /pacing (owned by the pacing worker). */
      <section id="learning" className="scroll-mt-20 space-y-4">
        <div className="flex items-baseline justify-between">
          <h2 className="text-lg font-semibold text-foreground">What is working</h2>
          <span className="text-xs text-muted-2">
            For comparison only — these results never publish anything or change approval.
          </span>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-2xl border border-stroke bg-surface">
            <div className="border-b border-stroke px-5 py-4 text-sm text-foreground/70">
              How each template is doing
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-muted-2">
                  <tr>
                    <th className="px-5 py-3 font-medium">Template</th>
                    <th className="px-5 py-3 font-medium">Kind</th>
                    <th className="px-5 py-3 font-medium">Posts</th>
                    <th className="px-5 py-3 font-medium">Mean engagement</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stroke">
                  {(abPerformance?.templates || []).map((t) => (
                    <tr key={`${t.kind}:${t.template_key}`} className="text-foreground/80">
                      <td data-label="Template" className="px-5 py-4 font-mono text-xs text-foreground">{t.template_key}</td>
                      <td data-label="Kind" className="px-5 py-4 text-xs text-muted">{t.kind}</td>
                      <td data-label="Posts" className="px-5 py-4 text-xs text-muted">{t.posts}</td>
                      <td data-label="Mean engagement" className="px-5 py-4 text-xs text-muted">
                        {(Number(t.mean_engagement_rate || 0) * 100).toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                  {(abPerformance?.templates || []).length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-5 py-6">
                        <EmptyState compact icon="chart" title="No measured data yet" message="Publish posts and refresh analytics — results appear here once real metrics arrive." />
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-2xl border border-stroke bg-surface">
            <div className="border-b border-stroke px-5 py-4 text-sm text-foreground/70">
              Measured posts by topic area
            </div>
            <div className="space-y-2 p-5">
              {(abPerformance?.niches || []).length > 0 ? (
                (abPerformance.niches || []).map((n) => (
                  <div key={n.niche} className="rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground/75">
                    <span className="font-medium text-foreground/85">{n.niche}</span>
                    <span className="text-muted"> — {n.posts} measured post(s) across {n.tests} comparison(s): {n.templates.join(", ")}</span>
                  </div>
                ))
              ) : (
                <EmptyState compact icon="chart" title="No measured comparisons yet"
                  message="Start a comparison below. Once both options have published posts with real numbers, the winner shows here." />
              )}
            </div>
          </div>
        </div>

        <ABTestsClient
          agents={agentOptions}
          initialTests={abTests?.tests || []}
          agentFilter={filters.agent_id}
          knownTemplates={[...new Set([
            ...(templatePerf.templates || []).map((t) => t.template_key),
            ...(abPerformance?.templates || []).map((t) => t.template_key),
          ])]}
          timezone={accountTimezone}
        />

        <div className="rounded-2xl border border-stroke bg-surface">
          <div className="border-b border-stroke px-5 py-4 text-sm text-foreground/70">
            Template performance from your published posts
            <span className="ml-2 text-xs text-muted-2">Latest measured numbers per post; templates with no measurements are not listed.</span>
          </div>
          {(templatePerf.templates || []).length === 0 ? (
            <div className="p-5">
              <EmptyState compact icon="chart" title="No template data yet"
                message="Publish posts that use a template and refresh analytics — measured templates appear here." />
            </div>
          ) : (
            <ul className="divide-y divide-stroke px-5 text-sm">
              {(templatePerf.templates || []).map((t) => (
                <li key={t.template_key} className="flex flex-wrap justify-between gap-2 py-3 text-muted">
                  <span className="min-w-0 break-words font-mono text-foreground">{t.template_key}</span>
                  <span>
                    {t.posts} measured post(s) · average {t.avg_engagement_points?.toFixed(1) ?? "—"} points
                    {t.avg_engagement_rate != null
                      ? ` · ${(t.avg_engagement_rate * 100).toFixed(2)}% of viewers reacted`
                      : " · no view counts yet"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-2xl border border-stroke bg-surface">
          <div className="border-b border-stroke px-5 py-4">
            <span className="text-sm text-foreground/70">Posting pace</span>
            <span className="ml-2 text-xs text-muted-2">How often each topic area posts, based on results so far.</span>
          </div>
          <PacingGroups groups={pacingDisplayGroups} />
        </div>
      </section>
            ),
          },
        ]}
      />
    </div>
  );
}
