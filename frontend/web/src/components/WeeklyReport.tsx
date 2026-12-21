"use client";

import { useCallback, useEffect, useState } from "react";
import { apiDownload, apiGetJson } from "@/lib/api";
import { bool, cleanRows, droppedNote, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";

type Report = {
  week_start: string;
  week_end: string;
  timezone: string;
  posts_published: number;
  posts_measured: number;
  engagement: { likes: number; comments: number; shares: number; impressions: number; engagement_points: number };
  avg_engagement_points: number | null;
  top_post: {
    post_id: number; snippet: string; content_type: string;
    agent_name: string | null; page_name: string | null;
    published_time: string | null; likes: number; comments: number;
    shares: number; impressions: number; engagement_points: number; measured: boolean;
  } | null;
  followers: {
    total_delta: number | null;
    pages_measured?: number;
    pages: { page_id: number; page_name: string | null; platform: string; followers: number | null; delta: number | null; delta_reason?: string | null; sampled_at?: string | null }[];
  };
  instagram?: {
    posts_crossposted: number; posts_measured: number; measured: boolean; reason: string;
    totals?: { reach: number | null; likes: number | null; comments: number | null; shares: number | null; saved: number | null };
  };
  next_week_queue: {
    post_id: number; content_type: string; snippet: string;
    scheduled_time: string | null; agent_name: string | null; page_name: string | null;
  }[];
  next_week_scheduled: number;
  drafts_waiting: number;
  copy_text: string;
};

/** Wave 66: a report in the wrong shape is an honest error with
 * retry; bad follower/queue rows are dropped and counted. */
function cleanReport(raw: unknown): { report: Report; dropped: number } | null {
  if (!isRec(raw) || !isRec(raw.engagement) || !isRec(raw.followers)
      || !Array.isArray(raw.followers.pages) || !Array.isArray(raw.next_week_queue)) return null;
  const cnt = (v: unknown) => Math.max(0, num(v, 0));
  const opt = (v: unknown, max = 500) => (typeof v === "string" ? v.slice(0, max) : null);
  const pages = cleanRows(raw.followers.pages, (row) => {
    const pageId = idNum(row.page_id);
    if (pageId === null) return null;
    return {
      page_id: pageId, page_name: opt(row.page_name, 200),
      platform: str(row.platform, "", 60),
      followers: numOrNull(row.followers), delta: numOrNull(row.delta),
      delta_reason: opt(row.delta_reason, 300), sampled_at: opt(row.sampled_at, 80),
    };
  }, (pg) => pg.page_id);
  const queue = cleanRows(raw.next_week_queue, (row) => {
    const postId = idNum(row.post_id);
    if (postId === null) return null;
    return {
      post_id: postId, content_type: str(row.content_type, "post", 80) || "post",
      snippet: str(row.snippet, "", 1000),
      scheduled_time: opt(row.scheduled_time, 80),
      agent_name: opt(row.agent_name, 200), page_name: opt(row.page_name, 200),
    };
  }, (item) => item.post_id);
  const top = isRec(raw.top_post) && idNum(raw.top_post.post_id) !== null ? {
    post_id: idNum(raw.top_post.post_id) as number,
    snippet: str(raw.top_post.snippet, "", 1000),
    content_type: str(raw.top_post.content_type, "post", 80) || "post",
    agent_name: opt(raw.top_post.agent_name, 200),
    page_name: opt(raw.top_post.page_name, 200),
    published_time: opt(raw.top_post.published_time, 80),
    likes: cnt(raw.top_post.likes), comments: cnt(raw.top_post.comments),
    shares: cnt(raw.top_post.shares), impressions: cnt(raw.top_post.impressions),
    engagement_points: num(raw.top_post.engagement_points, 0),
    measured: bool(raw.top_post.measured),
  } : null;
  const ig = isRec(raw.instagram) ? {
    posts_crossposted: cnt(raw.instagram.posts_crossposted),
    posts_measured: cnt(raw.instagram.posts_measured),
    measured: bool(raw.instagram.measured),
    reason: str(raw.instagram.reason, "", 500),
    totals: isRec(raw.instagram.totals) ? {
      reach: numOrNull(raw.instagram.totals.reach),
      likes: numOrNull(raw.instagram.totals.likes),
      comments: numOrNull(raw.instagram.totals.comments),
      shares: numOrNull(raw.instagram.totals.shares),
      saved: numOrNull(raw.instagram.totals.saved),
    } : undefined,
  } : undefined;
  return {
    dropped: pages.dropped + queue.dropped,
    report: {
      week_start: str(raw.week_start, "", 20),
      week_end: str(raw.week_end, "", 20),
      timezone: str(raw.timezone, "UTC", 80) || "UTC",
      posts_published: cnt(raw.posts_published),
      posts_measured: cnt(raw.posts_measured),
      engagement: {
        likes: cnt(raw.engagement.likes), comments: cnt(raw.engagement.comments),
        shares: cnt(raw.engagement.shares), impressions: cnt(raw.engagement.impressions),
        engagement_points: num(raw.engagement.engagement_points, 0),
      },
      avg_engagement_points: numOrNull(raw.avg_engagement_points),
      top_post: top,
      followers: {
        total_delta: numOrNull(raw.followers.total_delta),
        pages_measured: numOrNull(raw.followers.pages_measured) ?? undefined,
        pages: pages.rows,
      },
      instagram: ig,
      next_week_queue: queue.rows,
      next_week_scheduled: cnt(raw.next_week_scheduled),
      drafts_waiting: cnt(raw.drafts_waiting),
      copy_text: str(raw.copy_text, "", 20000),
    },
  };
}

function shiftWeek(weekStart: string, days: number): string {
  const date = new Date(`${weekStart}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** Wave 4 in-app weekly report: view + copy text. No email is sent. */
export function WeeklyReport() {
  const [report, setReport] = useState<Report | null>(null);
  const [dropped, setDropped] = useState(0);
  const [weekStart, setWeekStart] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const load = useCallback(async (start: string) => {
    setLoading(true); setError(""); setCopied(false);
    try {
      const qs = start ? `?week_start=${encodeURIComponent(start)}` : "";
      const cleaned = cleanReport(await apiGetJson<unknown>(`/analytics/weekly-report${qs}`));
      if (!cleaned) throw new Error("The weekly report came back in an unexpected shape, so nothing is shown rather than guessed. Try again in a moment.");
      setReport(cleaned.report);
      setDropped(cleaned.dropped);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the weekly report.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(weekStart), 0);
    return () => window.clearTimeout(timer);
  }, [load, weekStart]);

  async function copyText() {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(report.copy_text);
    } catch {
      const area = document.createElement("textarea");
      area.value = report.copy_text;
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    setCopied(true);
  }

  const stat = (label: string, value: string, hint?: string) => (
    <div className="panel min-w-0">
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-1 break-words text-2xl font-semibold">{value}</p>
      {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </div>
  );

  return (
    <section className="space-y-4" aria-label="Weekly report">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Weekly report</h2>
          <p className="text-sm text-muted">
            {report
              ? `${report.week_start} to ${report.week_end} (${report.timezone}) — downloadable email-ready export — no email sent by the app.`
              : "Your week at a glance — downloadable email-ready export — no email sent by the app."}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="action min-h-11" disabled={!report || loading}
            onClick={() => report && setWeekStart(shiftWeek(report.week_start, -7))}>
            ← Previous week
          </button>
          <button type="button" className="action min-h-11" disabled={loading || !weekStart}
            onClick={() => setWeekStart("")}>
            This week
          </button>
          <button type="button" className="action min-h-11" disabled={!report || loading}
            onClick={() => report && setWeekStart(shiftWeek(report.week_start, 7))}>
            Next week →
          </button>
          <button type="button" className="action action-primary min-h-11"
            disabled={!report} onClick={() => void copyText()}>
            {copied ? "Copied ✓" : "Copy report text"}
          </button>
          <button type="button" className="action min-h-11" disabled={!report}
            onClick={() => report && void apiDownload(
              `/analytics/weekly-report/export?format=html&week_start=${report.week_start}`,
              `weekly-report-${report.week_start}.html`).catch(() => setError("Download failed. Try again."))}>
            Download email HTML
          </button>
          <button type="button" className="action min-h-11" disabled={!report}
            onClick={() => report && void apiDownload(
              `/analytics/weekly-report/export?format=text&week_start=${report.week_start}`,
              `weekly-report-${report.week_start}.txt`).catch(() => setError("Download failed. Try again."))}>
            Download email text
          </button>
        </div>
      </div>

      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {droppedNote(dropped, "report row")}{" "}
          <button type="button" className="underline" onClick={() => void load(weekStart)}>Try again</button>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="panel text-sm text-danger">{error}{" "}
          <button type="button" className="underline" onClick={() => void load(weekStart)}>Try again</button>
        </p>
      ) : null}
      {loading && !report ? <p className="panel text-sm text-muted">Building your weekly report…</p> : null}

      {report ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {stat("Posts published", String(report.posts_published),
              `${report.posts_measured} with measured engagement`)}
            {stat("Engagement points",
              report.posts_measured ? String(report.engagement.engagement_points) : "—",
              report.avg_engagement_points == null
                ? "Not measured yet — unmeasured posts are not counted as zero"
                : `${report.avg_engagement_points.toFixed(1)} avg per measured post (measured posts only)`)}
            {stat("Likes · comments · shares",
              report.posts_measured
                ? `${report.engagement.likes} · ${report.engagement.comments} · ${report.engagement.shares}`
                : "—",
              report.posts_measured
                ? `${report.engagement.impressions.toLocaleString()} impressions (measured posts only)`
                : "Not measured yet")}
            {stat("Follower change",
              report.followers.total_delta == null
                ? "—"
                : `${report.followers.total_delta > 0 ? "+" : ""}${report.followers.total_delta}`,
              report.followers.total_delta == null
                ? "No in-week follower sample with a baseline yet, so no delta to report"
                : `Across ${report.followers.pages_measured ?? report.followers.pages.length} measured Page(s) this week`)}
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <article className="panel space-y-2">
              <h3 className="font-semibold">Top post</h3>
              {report.top_post ? (
                <>
                  <p className="break-words text-sm text-foreground/90">{report.top_post.snippet || "(no text)"}</p>
                  <p className="text-xs text-muted">
                    {[report.top_post.agent_name, report.top_post.page_name,
                      report.top_post.content_type.replace("_", " ")].filter(Boolean).join(" · ")}
                  </p>
                  <p className="text-sm text-muted">
                    {report.top_post.engagement_points} points · {report.top_post.likes} likes ·{" "}
                    {report.top_post.comments} comments · {report.top_post.shares} shares ·{" "}
                    {report.top_post.impressions.toLocaleString()} impressions
                    {report.top_post.measured ? "" : " (not measured yet)"}
                  </p>
                </>
              ) : (
                <p className="text-sm text-muted">
                  {report.posts_published
                    ? "None of this week's posts are measured yet, so no top post is claimed."
                    : "Nothing published this week yet."}
                </p>
              )}
              {report.instagram?.posts_crossposted ? (
                report.instagram.measured && report.instagram.totals ? (
                  <p className="pt-2 text-sm text-muted">
                    Instagram: {report.instagram.posts_crossposted} post(s) cross-posted,{" "}
                    {report.instagram.posts_measured} measured —{" "}
                    {([
                      ["reach", report.instagram.totals.reach],
                      ["likes", report.instagram.totals.likes],
                      ["comments", report.instagram.totals.comments],
                      ["shares", report.instagram.totals.shares],
                      ["saved", report.instagram.totals.saved],
                    ] as const)
                      .filter(([, value]) => value != null)
                      .map(([label, value]) => `${(value as number).toLocaleString()} ${label}`)
                      .join(" · ") || "Meta returned no metric values"}
                    {" "}(measured posts only)
                    {report.instagram.posts_measured < report.instagram.posts_crossposted
                      ? `; the rest remain unmeasured (needs the instagram_manage_insights permission).`
                      : "."}
                  </p>
                ) : (
                  <p className="pt-2 text-sm text-muted">
                    Instagram: {report.instagram.posts_crossposted} post(s) cross-posted this week.
                    Instagram engagement is not measured yet — it needs the
                    instagram_manage_insights permission (Meta App Review) — so no
                    Instagram numbers are shown rather than zeros.
                  </p>
                )
              ) : null}
              {report.followers.pages.length ? (
                <div className="space-y-1 pt-2">
                  <h4 className="text-sm font-medium">Followers by Page</h4>
                  {report.followers.pages.map((page) => (
                    <p key={page.page_id} className="flex flex-wrap justify-between gap-2 text-sm text-muted">
                      <span className="min-w-0 break-words">{page.page_name || page.platform}</span>
                      <span>
                        {page.followers == null ? "no sample" : page.followers.toLocaleString()}
                        {page.delta == null
                          ? page.delta_reason ? ` (${page.delta_reason})` : ""
                          : ` (${page.delta > 0 ? "+" : ""}${page.delta})`}
                      </span>
                    </p>
                  ))}
                </div>
              ) : null}
            </article>

            <article className="panel space-y-2">
              <h3 className="font-semibold">
                Next week&apos;s queue ({report.next_week_scheduled} scheduled · {report.drafts_waiting} draft{report.drafts_waiting === 1 ? "" : "s"} waiting)
              </h3>
              {report.next_week_queue.length ? (
                <ul className="space-y-2">
                  {report.next_week_queue.map((item) => (
                    <li key={item.post_id} className="rounded-xl border border-stroke bg-inset px-3 py-2">
                      <p className="break-words text-sm text-foreground/90">{item.snippet || "(no text)"}</p>
                      <p className="mt-0.5 text-xs text-muted">
                        {item.scheduled_time
                          ? new Date(item.scheduled_time).toLocaleString()
                          : "No time set"}
                        {[item.agent_name, item.page_name].filter(Boolean).length
                          ? ` · ${[item.agent_name, item.page_name].filter(Boolean).join(" · ")}` : ""}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted">
                  Nothing scheduled for next week yet — queue posts in the Scheduler
                  or convert an idea into a draft.
                </p>
              )}
            </article>
          </div>

          <details className="panel">
            <summary className="min-h-11 cursor-pointer font-medium">Report text (what Copy puts on your clipboard)</summary>
            <pre className="mt-3 whitespace-pre-wrap break-words rounded-xl border border-stroke bg-inset p-3 text-sm text-foreground/90">
              {report.copy_text}
            </pre>
          </details>
        </>
      ) : null}
    </section>
  );
}
