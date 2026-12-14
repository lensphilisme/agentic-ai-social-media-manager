import { MetricLineChart } from "@/components/MetricLineChart";
import { PacingGroups, type PacingGroup } from "@/components/PacingGroups";
import { SectionTabs } from "@/components/SectionTabs";
import { TopBar } from "@/components/TopBar";
import { EmptyState } from "@/components/EmptyState";
import { apiGetJson } from "@/lib/server-api";

export default async function AnalyticsPage() {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);

  type Overview = {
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
    }[];
  };
  type BestTypes = {
    buckets: { content_type: string; avg_engagement_points: number; posts: number }[];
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
  type ABTests = {
    tests: {
      id: number;
      niche: string;
      kind: string;
      template_a: string;
      template_b: string;
      status: string;
      winner: string | null;
      winner_margin_pct: number | null;
      samples_a: number;
      samples_b: number;
    }[];
  };
  // Pacing shape is owned by the pacing worker (GET /pacing); render
  // whatever it returns read-only, and degrade to "no data yet" if the
  // endpoint is not live yet.
  type PacingData = unknown;

  // MVP: follower growth uses the first page for the user (same as dashboard overview).
  const results = await Promise.allSettled([
    apiGetJson<Overview>(`/dashboard/overview?user_id=${userId}&days=30`),
    apiGetJson<EngagementSeries>("/analytics/engagement-rate?limit=60"),
    apiGetJson<TopPosts>("/analytics/top-posts"),
    apiGetJson<BestTypes>("/analytics/best-content-type"),
    apiGetJson<ABPerformance>("/ab/performance"),
    apiGetJson<ABTests>("/ab/tests"),
    apiGetJson<PacingData>("/pacing"),
  ]);
  // Learning-loop fetches (indices 4-6) fail soft: /pacing may not be
  // live yet and A/B data is empty until real metrics arrive, so only
  // the core analytics feeds count toward the alert banner.
  const failed = results.slice(0, 4).some((result) => result.status === "rejected");
  const overview = results[0].status === "fulfilled" ? results[0].value : null;
  const engagement = results[1].status === "fulfilled" ? results[1].value : { series: [] };
  const topPosts = results[2].status === "fulfilled" ? results[2].value : { posts: [] };
  const bestTypes = results[3].status === "fulfilled" ? results[3].value : { buckets: [] };
  const abPerformance =
    results[4].status === "fulfilled" ? results[4].value : { templates: [], niches: [] };
  const abTests = results[5].status === "fulfilled" ? results[5].value : { tests: [] };
  const pacingData = results[6].status === "fulfilled" ? results[6].value : null;

  const followerSeries =
    overview?.follower_growth?.map((p) => ({ x: p.day, y: p.fan_count })) ?? [];

  const er = (engagement?.series || [])
    .filter((x) => Boolean(x.published_time))
    .slice()
    .reverse();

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
  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL || "/api/backend";

  return (
    <div className="space-y-7">
      <TopBar title="Analytics" />
      {failed ? <div role="alert" className="rounded-xl border border-rose-300/30 bg-rose-300/10 p-4 text-sm text-danger">Some analytics could not be loaded. Refresh after checking the API connection.</div> : null}

      {/* One section at a time: the page used to stack Overview / Engagement /
          Top posts / Learning loop into one long scroll behind a sticky anchor
          nav. Tabs keep each dashboard section one focused screen; the
          server-side fetches above are untouched and every section is passed
          in as tab content. */}
      <SectionTabs
        defaultTab="overview"
        tabs={[
          {
            id: "overview",
            label: "Overview",
            content: (
      <section id="overview" className="grid scroll-mt-20 grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <MetricLineChart title={overview?.followers_series?.length ? "Page followers" : "Page likes"} points={overview?.followers_series?.length ? overview.followers_series.map(point => ({ x: point.day, y: point.followers_count })) : followerSeries} />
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
                  avg {Number(b.avg_engagement_points || 0).toFixed(1)} | {b.posts} posts
                </span>
              </div>
            ))}
            {(bestTypes?.buckets || []).length === 0 ? (
              <EmptyState compact icon="chart" title="No data yet" message="Publish a few posts, then refresh analytics from the Dashboard." ctaHref="/dashboard" ctaLabel="Go to Dashboard" />
            ) : null}
          </div>
        </div>
      </section>
            ),
          },
          {
            id: "engagement",
            label: "Engagement",
            content: (
      <section id="engagement" className="grid scroll-mt-20 grid-cols-1 gap-4 lg:grid-cols-2">
        <MetricLineChart
          title="Engagement Rate"
          subtitle="Engagement rate per post (latest 60)"
          points={engagementRateSeries}
          formatY={(y) => `${y.toFixed(2)}%`}
        />
        <MetricLineChart
          title="Post Impressions"
          subtitle="Impressions per post (latest 60)"
          points={impressionsSeries}
        />
      </section>
            ),
          },
          {
            id: "top-posts",
            label: "Top posts",
            content: (
      <section id="top-posts" className="scroll-mt-20 rounded-2xl border border-stroke bg-surface">
        <div className="border-b border-stroke px-5 py-4 text-sm text-foreground/70">
          Top performing posts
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
              {(topPosts?.posts || []).slice(0, 12).map((p) => (
                <tr key={p.post_id} className="text-foreground/80">
                  <td data-label="Post" className="px-5 py-4">
                    <div className="font-medium text-foreground">Post {p.post_id}</div>
                    <div className="mt-1 font-mono text-xs text-muted-2">
                      {p.platform_post_id || "-"}
                    </div>
                  </td>
                  <td data-label="Type" className="px-5 py-4 text-xs text-muted">{p.content_type}</td>
                  <td data-label="Engagement" className="px-5 py-4 text-xs text-muted">
                    {p.engagement_points} pts | {(Number(p.engagement_rate || 0) * 100).toFixed(2)}%
                  </td>
                  <td data-label="Published" className="px-5 py-4 text-xs text-muted">
                    {p.published_time ? new Date(p.published_time).toLocaleString() : "-"}
                  </td>
                </tr>
              ))}
              {(topPosts?.posts || []).length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-6">
                    <EmptyState compact icon="chart" title="No post analytics yet" message="Publish a few posts, then refresh analytics from the Dashboard." ctaHref="/dashboard" ctaLabel="Go to Dashboard" />
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>

            ),
          },
          {
            id: "learning",
            label: "Learning loop",
            content: (
      /* Learning loop (P3): A/B template selection by measured performance.
         Every number comes from GET /ab/performance and GET /ab/tests;
         empty states say so — nothing here is invented. Pacing is
         read-only display from GET /pacing (owned by the pacing worker). */
      <section id="learning" className="scroll-mt-20 space-y-4">
        <div className="flex items-baseline justify-between">
          <h2 className="text-lg font-semibold text-foreground">Learning loop</h2>
          <span className="text-xs text-muted-2">
            Rank-only — A/B results never publish anything or change approval.
          </span>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-2xl border border-stroke bg-surface">
            <div className="border-b border-stroke px-5 py-4 text-sm text-foreground/70">
              Per-template performance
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
              A/B tests by niche
            </div>
            <div className="space-y-2 p-5">
              {(abTests?.tests || []).map((t) => (
                <div
                  key={t.id}
                  className="rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground/75"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-foreground/85">
                      {t.niche} · {t.kind}
                    </span>
                    <span className="text-xs text-muted-2">{t.status}</span>
                  </div>
                  <div className="mt-1 font-mono text-xs text-muted-2">
                    {t.template_a} ({t.samples_a}) vs {t.template_b} ({t.samples_b})
                  </div>
                  <div className="mt-1 text-xs text-muted">
                    {t.status === "decided" && t.winner
                      ? `Winner: ${t.winner} by ${t.winner_margin_pct != null ? `${Number(t.winner_margin_pct).toFixed(1)}%` : "—"}`
                      : "Awaiting metrics — no winner yet (needs 3+ posts per variant and a 10% margin)."}
                  </div>
                </div>
              ))}
              {(abTests?.tests || []).length === 0 ? (
                <EmptyState compact icon="chart" title="No A/B tests yet" message="Once both templates in a test have published posts with real metrics, the winner shows here." />
              ) : null}
              {(abPerformance?.niches || []).length > 0 ? (
                <div className="pt-2 text-xs text-muted-2">
                  {(abPerformance.niches || [])
                    .map((n) => `${n.niche}: ${n.posts} measured posts across ${n.tests} test(s)`)
                    .join(" · ")}
                </div>
              ) : null}
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-stroke bg-surface">
          <div className="flex items-center justify-between border-b border-stroke px-5 py-4">
            <span className="text-sm text-foreground/70">Pacing (read-only)</span>
            <a
              className="text-xs text-muted underline underline-offset-2 hover:text-foreground/85"
              href={`${apiBase}/pacing`}
              target="_blank"
              rel="noreferrer"
            >
              View / edit via API
            </a>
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
