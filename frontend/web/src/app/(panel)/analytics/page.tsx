import { MetricLineChart } from "@/components/MetricLineChart";
import { PacingGroups, type PacingGroup } from "@/components/PacingGroups";
import { SectionTabs } from "@/components/SectionTabs";
import { TopBar } from "@/components/TopBar";
import { EmptyState } from "@/components/EmptyState";
import { apiGetJson } from "@/lib/server-api";
import { asArr, bool, cleanRows, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";
import Link from "next/link";
import { formatWhen, DEFAULT_TIMEZONE } from "@/lib/display-time";
import type { ABTest } from "./ABTestsClient";
import { AnalyticsFilters } from "./AnalyticsFilters";
import { TemplatePerfTable, TopPostsTable } from "./AnalyticsTables";
import dynamic from "next/dynamic";
import { ListSkeleton } from "@/components/Skeleton";

// Wave 21: weekly-report and A/B panels are tab content; load lazily.
const PanelLoading = () => <ListSkeleton label="Loading panel…" rows={2} />;
const WeeklyReport = dynamic(
  () => import("@/components/WeeklyReport").then((m) => m.WeeklyReport),
  { loading: PanelLoading },
);
const ABTestsClient = dynamic(
  () => import("./ABTestsClient").then((m) => m.ABTestsClient),
  { loading: PanelLoading },
);

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Analytics · Agentic Panel" };

type AnalyticsSearch = {
  tab?: string; agent_id?: string; page_id?: string;
  date_from?: string; date_to?: string; post_id?: string;
};

export default async function AnalyticsPage({ searchParams }: { searchParams: Promise<AnalyticsSearch> }) {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const params = await searchParams;
  // Wave 64: a date must be a real calendar date (2026-02-30 used to
  // pass the format check and silently shift the range), and a
  // reversed / >366-day range is dropped whole — the client form
  // already refuses to submit those, so only a hand-edited or stale
  // link can carry them.
  const dateOk = (v?: string) => {
    if (!v || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return "";
    const [y, m, d] = v.split("-").map(Number);
    const probe = new Date(Date.UTC(y, m - 1, d));
    return probe.getUTCFullYear() === y && probe.getUTCMonth() === m - 1
      && probe.getUTCDate() === d ? v : "";
  };
  const idOk = (v?: string) => (v && /^\d+$/.test(v) ? v : "");
  const filters = {
    agent_id: idOk(params.agent_id), page_id: idOk(params.page_id),
    date_from: dateOk(params.date_from), date_to: dateOk(params.date_to),
  };
  if (filters.date_from && filters.date_to
      && (filters.date_from > filters.date_to
        || (Date.parse(filters.date_to) - Date.parse(filters.date_from)) / 86400000 > 366)) {
    filters.date_from = "";
    filters.date_to = "";
  }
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
    apiGetJson<unknown>(`/dashboard/overview?user_id=${userId}&days=${rangeDays}`),
    apiGetJson<unknown>(withQs("/analytics/engagement-rate", "limit=60")),
    apiGetJson<unknown>(withQs("/analytics/top-posts", "limit=25")),
    apiGetJson<unknown>(withQs("/analytics/best-content-type", `days=${rangeDays}`)),
    apiGetJson<unknown>(filters.agent_id ? `/ab/performance?agent_id=${filters.agent_id}` : "/ab/performance"),
    apiGetJson<unknown>(filters.agent_id ? `/ab/tests?agent_id=${filters.agent_id}` : "/ab/tests"),
    apiGetJson<PacingData>("/pacing"),
    apiGetJson<unknown>(`/agents?user_id=${userId}&summary=true`),
    apiGetJson<unknown>(`/pages?user_id=${userId}`),
    apiGetJson<unknown>(withQs("/analytics/best-time")),
    apiGetJson<unknown>(withQs("/analytics/template-performance")),
    selectedPostId
      ? apiGetJson<unknown>(`/analytics/posts/${selectedPostId}/insights`)
      : Promise.reject(new Error("no post selected")),
    filters.page_id
      ? apiGetJson<unknown>(`/analytics/follower-growth?page_id=${filters.page_id}&days=${rangeDays}`)
      : Promise.reject(new Error("no page selected")),
  ]);
  // Wave 66: shape guards for every feed. A feed in the wrong shape
  // counts as failed (honest section error); bad rows inside a good
  // feed are dropped and counted in the banner below. Nothing here
  // may crash the page (`buckets.map` on a string, `avg.toFixed` on
  // a string, `templates.join` on a string, …).
  const drops: number[] = [];
  const cnt = (v: unknown) => Math.max(0, num(v, 0));
  const optStr = (v: unknown, max = 500) => (typeof v === "string" ? v.slice(0, max) : null);
  const cleanOverview = (raw: unknown): Overview | null => {
    if (!isRec(raw) || !Array.isArray(raw.follower_growth)) return null;
    const growth = cleanRows(raw.follower_growth, (row) => {
      const day = str(row.day, "", 40);
      return day ? { day, fan_count: cnt(row.fan_count) } : null;
    }, (r) => r.day);
    const series = cleanRows(raw.followers_series ?? [], (row) => {
      const day = str(row.day, "", 40);
      return day ? { day, followers_count: cnt(row.followers_count) } : null;
    }, (r) => r.day);
    drops.push(growth.dropped, series.dropped);
    return {
      timezone: str(raw.timezone, "", 80) || undefined,
      follower_growth: growth.rows,
      followers_series: series.rows,
    };
  };
  const cleanPostRow = (row: Record<string, unknown>) => {
    const postId = idNum(row.post_id);
    if (postId === null) return null;
    return {
      post_id: postId,
      platform_post_id: optStr(row.platform_post_id, 200),
      published_time: optStr(row.published_time, 80),
      content_type: str(row.content_type, "post", 80) || "post",
      engagement_points: num(row.engagement_points, 0),
      engagement_rate: num(row.engagement_rate, 0),
      impressions: cnt(row.impressions),
      measured: typeof row.measured === "boolean" ? row.measured : undefined,
      likes: cnt(row.likes), comments: cnt(row.comments), shares: cnt(row.shares),
    };
  };
  const value = (i: number) => results[i].status === "fulfilled"
    ? (results[i] as PromiseFulfilledResult<unknown>).value : null;

  const overview = cleanOverview(value(0));
  const engagementClean = isRec(value(1)) && Array.isArray((value(1) as Record<string, unknown>).series)
    ? cleanRows((value(1) as Record<string, unknown>).series, cleanPostRow, (r) => r.post_id) : null;
  if (engagementClean) drops.push(engagementClean.dropped);
  const engagement: EngagementSeries = { series: engagementClean?.rows ?? [] };
  const topClean = isRec(value(2)) && Array.isArray((value(2) as Record<string, unknown>).posts)
    ? cleanRows((value(2) as Record<string, unknown>).posts, (row) => {
        const base = cleanPostRow(row);
        return base ? {
          ...base,
          snippet: str(row.snippet, "", 1000) || undefined,
          template_key: optStr(row.template_key, 120),
          measured_at: optStr(row.measured_at, 80),
          stale: bool(row.stale),
          freshness_label: str(row.freshness_label, "", 200) || undefined,
        } : null;
      }, (r) => r.post_id) : null;
  if (topClean) drops.push(topClean.dropped);
  const topPosts: TopPosts = { posts: topClean?.rows ?? [] };
  const bestClean = isRec(value(3)) && Array.isArray((value(3) as Record<string, unknown>).buckets)
    ? cleanRows((value(3) as Record<string, unknown>).buckets, (row) => {
        const type = str(row.content_type, "", 80);
        return type ? {
          content_type: type,
          avg_engagement_points: numOrNull(row.avg_engagement_points),
          posts: cnt(row.posts),
          posts_measured: cnt(row.posts_measured),
        } : null;
      }, (r) => r.content_type) : null;
  if (bestClean) drops.push(bestClean.dropped);
  const bestTypes: BestTypes = { buckets: bestClean?.rows ?? [] };

  const abRaw = value(4);
  const abTemplates = isRec(abRaw) ? cleanRows(abRaw.templates, (row) => {
    const key = str(row.template_key, "", 120);
    return key ? {
      template_key: key, kind: str(row.kind, "", 80), posts: cnt(row.posts),
      unique_posts: cnt(row.unique_posts),
      mean_engagement_rate: num(row.mean_engagement_rate, 0),
      status: str(row.status, "", 60),
    } : null;
  }, (r) => r.template_key) : { rows: [], dropped: 0 };
  const abNiches = isRec(abRaw) ? cleanRows(abRaw.niches, (row) => {
    const niche = str(row.niche, "", 120);
    return niche ? {
      niche, posts: cnt(row.posts), tests: cnt(row.tests),
      templates: asArr(row.templates)
        .filter((t): t is string => typeof t === "string").map((t) => t.slice(0, 120)).slice(0, 50),
    } : null;
  }, (r) => r.niche) : { rows: [], dropped: 0 };
  drops.push(abTemplates.dropped, abNiches.dropped);
  const abPerformance: ABPerformance = { templates: abTemplates.rows, niches: abNiches.rows };

  const cleanVariant = (v: unknown) => isRec(v) ? {
    template_key: str(v.template_key, "", 120),
    samples: cnt(v.samples), samples_needed: cnt(v.samples_needed),
    mean_engagement_rate: numOrNull(v.mean_engagement_rate),
    mean_engagement_points: numOrNull(v.mean_engagement_points),
    total_impressions: cnt(v.total_impressions),
  } : undefined;
  const abTestsClean = isRec(value(5)) ? cleanRows((value(5) as Record<string, unknown>).tests, (row) => {
    const id = idNum(row.id);
    if (id === null) return null;
    const variants = isRec(row.variants)
      ? { a: cleanVariant(row.variants.a), b: cleanVariant(row.variants.b) } : null;
    return {
      id, agent_id: idNum(row.agent_id),
      niche: str(row.niche, "", 200), topic: optStr(row.topic, 500),
      kind: str(row.kind, "", 80), kind_label: str(row.kind_label, "", 120) || undefined,
      template_a: str(row.template_a, "", 120), template_b: str(row.template_b, "", 120),
      status: str(row.status, "", 60), winner: optStr(row.winner, 120),
      winner_margin_pct: numOrNull(row.winner_margin_pct),
      samples_a: cnt(row.samples_a), samples_b: cnt(row.samples_b),
      explanation: str(row.explanation, "", 2000) || undefined,
      can_decide: bool(row.can_decide),
      variants: variants?.a && variants?.b ? { a: variants.a, b: variants.b } : undefined,
    } as ABTest;
  }, (r) => r.id) : { rows: [] as ABTest[], dropped: 0 };
  drops.push(abTestsClean.dropped);
  const abTests: ABTests = { tests: abTestsClean.rows };
  const pacingData = value(6);

  const agentOptionsOk = Array.isArray(value(7));
  const agentClean = cleanRows<AgentOption>(value(7), (row) => {
    const id = idNum(row.id);
    const name = str(row.name, "", 200);
    return id === null || !name ? null : { id, name, niche: str(row.niche, "", 120) || undefined };
  }, (a) => a.id);
  const pageOptionsOk = Array.isArray(value(8));
  const pageClean = cleanRows<PageOption>(value(8), (row) => {
    const id = idNum(row.id);
    return id === null ? null : {
      id, page_name: optStr(row.page_name, 200), platform: str(row.platform, "", 60),
    };
  }, (pg) => pg.id);
  drops.push(agentClean.dropped, pageClean.dropped);
  const agentOptions = agentClean.rows;
  const pageOptions = pageClean.rows;

  const bestTimeRaw = value(9);
  const bestTime: BestTime | null = isRec(bestTimeRaw)
      && Array.isArray(bestTimeRaw.suggestions)
      && Array.isArray(bestTimeRaw.by_weekday) && Array.isArray(bestTimeRaw.by_hour)
    ? (() => {
        const suggestions = cleanRows(bestTimeRaw.suggestions, (row) => {
          const label = str(row.weekday_label, "", 40);
          const hour = num(row.hour, NaN);
          return label && Number.isFinite(hour) ? {
            weekday_label: label, hour: Math.min(23, Math.max(0, Math.round(hour))),
            posts: cnt(row.posts),
            avg_engagement_points: numOrNull(row.avg_engagement_points),
            avg_engagement_rate: numOrNull(row.avg_engagement_rate),
            vs_overall_pct: numOrNull(row.vs_overall_pct),
          } : null;
        }, (r) => `${r.weekday_label}-${r.hour}`);
        const byWeekday = cleanRows(bestTimeRaw.by_weekday, (row) => {
          const label = str(row.label, "", 40);
          return label ? { label, posts: cnt(row.posts), avg_engagement_points: numOrNull(row.avg_engagement_points) } : null;
        }, (r) => r.label);
        const byHour = cleanRows(bestTimeRaw.by_hour, (row) => {
          const hour = num(row.hour, NaN);
          return Number.isFinite(hour) ? {
            hour: Math.min(23, Math.max(0, Math.round(hour))),
            posts: cnt(row.posts), avg_engagement_points: numOrNull(row.avg_engagement_points),
          } : null;
        }, (r) => r.hour);
        drops.push(suggestions.dropped, byWeekday.dropped, byHour.dropped);
        return {
          sufficient: bool(bestTimeRaw.sufficient),
          reason: optStr(bestTimeRaw.reason, 1000),
          timezone: str(bestTimeRaw.timezone, DEFAULT_TIMEZONE, 80) || DEFAULT_TIMEZONE,
          posts_analyzed: cnt(bestTimeRaw.posts_analyzed),
          min_posts_needed: cnt(bestTimeRaw.min_posts_needed),
          suggestions: suggestions.rows, by_weekday: byWeekday.rows, by_hour: byHour.rows,
        };
      })()
    : null;

  const templateClean = isRec(value(10)) ? cleanRows((value(10) as Record<string, unknown>).templates, (row) => {
    const key = str(row.template_key, "", 120);
    return key ? {
      template_key: key, posts: cnt(row.posts), agents: cnt(row.agents),
      avg_engagement_points: numOrNull(row.avg_engagement_points),
      avg_engagement_rate: numOrNull(row.avg_engagement_rate),
      total_impressions: cnt(row.total_impressions),
    } : null;
  }, (r) => r.template_key) : { rows: [], dropped: 0 };
  drops.push(templateClean.dropped);
  const templatePerf: TemplatePerf = { templates: templateClean.rows };

  const insightsRaw = value(11);
  const postInsights: PostInsights | null = selectedPostId && isRec(insightsRaw) && isRec(insightsRaw.post)
      && idNum(insightsRaw.post.post_id) !== null
    ? (() => {
        const post = insightsRaw.post as Record<string, unknown>;
        const history = cleanRows(insightsRaw.history, (row) => ({
          timestamp: optStr(row.timestamp, 80),
          likes: cnt(row.likes), comments: cnt(row.comments), shares: cnt(row.shares),
          impressions: cnt(row.impressions),
          engagement_points: num(row.engagement_points, 0),
          engagement_rate: num(row.engagement_rate, 0),
        }), (_r, i) => i);
        const avg = isRec(insightsRaw.agent_average) ? insightsRaw.agent_average : {};
        const vs = isRec(insightsRaw.vs_agent_average) ? insightsRaw.vs_agent_average : {};
        const tp = isRec(insightsRaw.template_performance) ? insightsRaw.template_performance : null;
        return {
          post: {
            post_id: idNum(post.post_id) as number,
            snippet: str(post.snippet, "", 1000) || undefined,
            content_type: str(post.content_type, "post", 80) || "post",
            template_key: optStr(post.template_key, 120),
            published_time: optStr(post.published_time, 80),
            agent_name: optStr(post.agent_name, 200),
            page_name: optStr(post.page_name, 200),
            measured: bool(post.measured),
            measured_at: optStr(post.measured_at, 80),
            stale: bool(post.stale),
            freshness_label: str(post.freshness_label, "", 200) || undefined,
            likes: cnt(post.likes), comments: cnt(post.comments), shares: cnt(post.shares),
            impressions: cnt(post.impressions),
            engagement_points: num(post.engagement_points, 0),
            engagement_rate: num(post.engagement_rate, 0),
          },
          history: history.rows,
          agent_average: {
            posts: cnt(avg.posts),
            avg_engagement_points: numOrNull(avg.avg_engagement_points),
            avg_engagement_rate: numOrNull(avg.avg_engagement_rate),
            avg_impressions: numOrNull(avg.avg_impressions),
          },
          vs_agent_average: {
            engagement_points_delta_pct: numOrNull(vs.engagement_points_delta_pct),
            engagement_rate_delta_pct: numOrNull(vs.engagement_rate_delta_pct),
            impressions_delta_pct: numOrNull(vs.impressions_delta_pct),
          },
          template_performance: tp && str(tp.template_key, "", 120) ? {
            template_key: str(tp.template_key, "", 120),
            posts: cnt(tp.posts),
            avg_engagement_points: numOrNull(tp.avg_engagement_points),
            rank_by_points: numOrNull(tp.rank_by_points),
          } : null,
        };
      })()
    : null;
  const pageFollowers = filters.page_id ? cleanOverview(value(12)) : null;
  const dropped = drops.reduce((a, b) => a + b, 0);

  // Learning-loop fetches (indices 4-6) fail soft: /pacing may not be
  // live yet and A/B data is empty until real metrics arrive, so only
  // the core analytics feeds count toward the alert banner. A core
  // feed that arrived in the wrong shape counts as failed too.
  const failed = results.slice(0, 4).some((result) => result.status === "rejected")
    || !overview || !engagementClean || !topClean || !bestClean;
  const overviewFailed = results[0].status === "rejected" || !overview;
  const engagementFailed = results[1].status === "rejected" || !engagementClean;
  const topPostsFailed = results[2].status === "rejected" || !topClean;
  const bestTypesFailed = results[3].status === "rejected" || !bestClean;
  const sectionError = (what: string) => (
    <div role="alert" className="rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-4 text-sm text-danger">
      {what} could not be loaded. This is a loading problem, not missing data — refresh in a moment.
    </div>
  );
  const bestTimeFailed = results[9].status === "rejected" || !bestTime;
  const postInsightsFailed = Boolean(selectedPostId)
    && (results[11].status === "rejected" || !postInsights);

  // Wave 64: filter params that fell back server-side must not stay
  // in the URL — a copied link would perpetuate a deleted agent /
  // page / impossible date, and the filter bar would disagree with
  // the address bar. The client scrubs these via replaceState on
  // mount (no extra Back step). Agent/page ids are only judged when
  // their option list actually loaded: a failed options fetch must
  // never scrub a valid id.
  const invalidParams: string[] = [];
  if (params.agent_id !== undefined
      && (filters.agent_id !== params.agent_id
        || (results[7].status === "fulfilled" && agentOptionsOk
          && !agentOptions.some((a) => String(a.id) === filters.agent_id)))) {
    invalidParams.push("agent_id");
    filters.agent_id = "";
  }
  if (params.page_id !== undefined
      && (filters.page_id !== params.page_id
        || (results[8].status === "fulfilled" && pageOptionsOk
          && !pageOptions.some((pg) => String(pg.id) === filters.page_id)))) {
    invalidParams.push("page_id");
    filters.page_id = "";
  }
  if (params.date_from !== undefined && (!params.date_from || filters.date_from !== params.date_from)) {
    invalidParams.push("date_from");
  }
  if (params.date_to !== undefined && (!params.date_to || filters.date_to !== params.date_to)) {
    invalidParams.push("date_to");
  }
  if (params.post_id !== undefined && (!params.post_id || selectedPostId !== params.post_id)) {
    invalidParams.push("post_id");
  }
  const urlFiltersPresent = ["agent_id", "page_id", "date_from", "date_to"]
    .some((key) => params[key as keyof AnalyticsSearch] !== undefined);
  const hourLabel = (hour: number) =>
    hour === 0 ? "12 AM" : hour < 12 ? `${hour} AM` : hour === 12 ? "12 PM" : `${hour - 12} PM`;
  const deltaLabel = (value: number | null) =>
    value == null || !Number.isFinite(value) ? "no comparison yet" : `${value >= 0 ? "+" : ""}${value.toFixed(0)}% vs agent average`;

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
  const fmtPacingValue = (v: unknown): string => {
    try {
      return (typeof v === "object" ? JSON.stringify(v) ?? "—" : String(v)).slice(0, 500);
    } catch { return "—"; }
  };
  const pacingGroups = (data: unknown): PacingGroup[] => {
    if (data == null) return [];
    if (Array.isArray(data)) {
      return data.map((item, i) => {
        if (item != null && typeof item === "object") {
          const rec = item as Record<string, unknown>;
          const label = str(rec.niche ?? rec.agent_id ?? rec.id, `Entry ${i + 1}`, 200) || `Entry ${i + 1}`;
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
      {failed ? <div role="alert" className="rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-4 text-sm text-danger">Some numbers could not be loaded. Refresh in a moment — your data is not lost. <Link className="underline" href={`/analytics?tab=${activeTab}`}>Try again</Link></div> : null}
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {dropped} record{dropped === 1 ? "" : "s"} could not be shown because{" "}
          {dropped === 1 ? "its" : "their"} data was incomplete. The rest are shown below.{" "}
          <Link className="underline" href={`/analytics?tab=${activeTab}`}>Try again</Link>
        </p>
      ) : null}

      {/* One section at a time: the page used to stack Overview / Engagement /
          Top posts / Learning loop into one long scroll behind a sticky anchor
          nav. Tabs keep each dashboard section one focused screen; the
          server-side fetches above are untouched and every section is passed
          in as tab content. */}
      <AnalyticsFilters filters={filters} activeTab={activeTab} agentOptions={agentOptions} pageOptions={pageOptions} invalidParams={invalidParams} urlFiltersPresent={urlFiltersPresent} />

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
              <EmptyState compact icon="chart" title="No data yet" message="Publish a few posts first — numbers appear here once real metrics arrive." ctaHref="/studio?tab=ai" ctaLabel="Create your first post" />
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
        <TopPostsTable
          posts={(topPosts?.posts || []).slice(0, 25).map((p) => ({ ...p, href: postHref(p.post_id) }))}
          zone={accountTimezone}
          empty={topPostsFailed ? sectionError("Top posts") : (
            <EmptyState compact icon="chart" title="No post analytics yet" message="Publish a few posts first — measured posts will be listed here." ctaHref="/studio?tab=ai" ctaLabel="Create your first post" />
          )}
        />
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
                message={bestTime.reason || "Publish more posts and refresh analytics, then check back."} ctaHref="/studio?tab=ai" ctaLabel="Create a post" />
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
            <TemplatePerfTable
              templates={abPerformance?.templates || []}
              empty={<EmptyState compact icon="chart" title="No measured data yet" message="Publish posts and refresh analytics — results appear here once real metrics arrive." ctaHref="/studio?tab=ai" ctaLabel="Create a post" />}
            />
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
                message="Publish posts that use a template and refresh analytics — measured templates appear here." ctaHref="/templates" ctaLabel="Pick templates" />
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
