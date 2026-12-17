"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGetJson } from "@/lib/api";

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
    pages: { page_id: number; page_name: string | null; platform: string; followers: number | null; delta: number | null }[];
  };
  next_week_queue: {
    post_id: number; content_type: string; snippet: string;
    scheduled_time: string | null; agent_name: string | null; page_name: string | null;
  }[];
  next_week_scheduled: number;
  drafts_waiting: number;
  copy_text: string;
};

function shiftWeek(weekStart: string, days: number): string {
  const date = new Date(`${weekStart}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** Wave 4 in-app weekly report: view + copy text. No email is sent. */
export function WeeklyReport() {
  const [report, setReport] = useState<Report | null>(null);
  const [weekStart, setWeekStart] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const load = useCallback(async (start: string) => {
    setLoading(true); setError(""); setCopied(false);
    try {
      const qs = start ? `?week_start=${encodeURIComponent(start)}` : "";
      setReport(await apiGetJson<Report>(`/analytics/weekly-report${qs}`));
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
              ? `${report.week_start} to ${report.week_end} (${report.timezone}) — in-app only, no email sent.`
              : "Your week at a glance — in-app only, no email sent."}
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
        </div>
      </div>

      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {loading && !report ? <p className="panel text-sm text-muted">Building your weekly report…</p> : null}

      {report ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {stat("Posts published", String(report.posts_published),
              `${report.posts_measured} with measured engagement`)}
            {stat("Engagement points", String(report.engagement.engagement_points),
              report.avg_engagement_points == null
                ? "No measured posts yet"
                : `${report.avg_engagement_points.toFixed(1)} avg per measured post`)}
            {stat("Likes · comments · shares",
              `${report.engagement.likes} · ${report.engagement.comments} · ${report.engagement.shares}`,
              `${report.engagement.impressions.toLocaleString()} impressions`)}
            {stat("Follower change",
              report.followers.total_delta == null
                ? "—"
                : `${report.followers.total_delta > 0 ? "+" : ""}${report.followers.total_delta}`,
              report.followers.total_delta == null
                ? "No baseline sample yet, so no delta to report"
                : "Across your Pages this week")}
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
                <p className="text-sm text-muted">Nothing published this week yet.</p>
              )}
              {report.followers.pages.length ? (
                <div className="space-y-1 pt-2">
                  <h4 className="text-sm font-medium">Followers by Page</h4>
                  {report.followers.pages.map((page) => (
                    <p key={page.page_id} className="flex flex-wrap justify-between gap-2 text-sm text-muted">
                      <span className="min-w-0 break-words">{page.page_name || page.platform}</span>
                      <span>
                        {page.followers == null ? "no sample" : page.followers.toLocaleString()}
                        {page.delta == null ? "" : ` (${page.delta > 0 ? "+" : ""}${page.delta})`}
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
