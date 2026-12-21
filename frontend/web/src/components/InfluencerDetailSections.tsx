"use client";

/**
 * Wave 112: influencer detail body (dropped-records note, first-post
 * next step, niche/status summary, runs + channel-version panels)
 * localized via td() — the server page cannot read the device
 * locale, and EmptyState/aria-label props need plain strings, so
 * this client section owns them. The editor arrives as the settings
 * ReactNode from the server page, unchanged.
 */
import Link from "next/link";
import type { ReactNode } from "react";
import { EmptyState } from "@/components/EmptyState";
import { InfluencerDetailTabs } from "@/components/InfluencerEditor";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

export type DetailRun = { id: number; status: string; judge_score?: number | null };
export type DetailAsset = {
  id: number; platform: string; form: string; template_id?: string | null;
  text: string; series_id?: string | null; series_part?: number | null;
  series_total?: number | null; source: string; status: string;
};

export function InfluencerDetailSections({
  influencerId, dropped, niche, status, description, runs, assets, settings,
}: {
  influencerId: number;
  dropped: number;
  niche: string;
  status: string;
  description: string;
  runs: DetailRun[];
  assets: DetailAsset[];
  settings: ReactNode;
}) {
  const [locale] = useLocale();
  return (
    <>
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {td(locale, "influencerDropped", "{count} influencer records could not be shown because their data was incomplete. The rest are shown below — try again in a moment.", { count: String(dropped) })}{" "}
          <Link className="underline" href={`/influencers/${influencerId}`}>
            {td(locale, "tryAgain", "Try again")}
          </Link>
        </p>
      ) : null}
      {runs.length === 0 ? (
        <section aria-label={td(locale, "nextStepLabel", "Next step")} className="panel flex flex-wrap items-center justify-between gap-3">
          <p className="min-w-0 text-sm">
            <strong className="font-medium">{td(locale, "nextFirstPostTitle", "Next: make your first post.")}</strong>{" "}
            <span className="text-muted">{td(locale, "nextFirstPostBody", "Generate one test post and check every slide/frame with your own eyes before trusting automation. Nothing publishes until you approve or schedule it.")}</span>
          </p>
          <span className="flex flex-wrap gap-2">
            <Link href="/studio?tab=ai" className="action action-primary min-h-11">{td(locale, "makeFirstPost", "Make your first post")}</Link>
            <Link href="/scheduler" className="action min-h-11">{td(locale, "seeCalendar", "See the calendar")}</Link>
          </span>
        </section>
      ) : null}
      <p className="text-sm text-muted">
        {niche ? td(locale, "nicheValue", "Niche: {niche}", { niche }) : td(locale, "noNicheYet", "No niche set yet")} ·{" "}
        {status === "active" ? td(locale, "statusRunning", "Running") : status === "paused" ? td(locale, "statusPaused", "Paused") : td(locale, "statusOff", "Off")} ·{" "}
        {description || td(locale, "noDescription", "No description.")}
      </p>
      <InfluencerDetailTabs
        settings={settings}
        runs={
          <section className="panel space-y-4">
            <h2 className="font-semibold">{td(locale, "recentRuns", "Recent runs")}</h2>
            {!runs.length ? (
              <EmptyState compact icon="activity" title={td(locale, "noRunsYet", "No automatic runs yet")} message={td(locale, "noRunsBody", "Once this influencer is active, each run — what it drafted, checked, and posted — will be listed here.")} ctaHref="/studio?tab=ai" ctaLabel={td(locale, "makeFirstPost", "Make your first post")} />
            ) : (
              <ul className="space-y-2 text-sm">
                {runs.map((r) => (
                  <li key={r.id} className="flex flex-wrap justify-between gap-2">
                    <span>{td(locale, "automaticRun", "Automatic run")}</span>
                    <span>
                      {r.status}
                      {r.judge_score !== null && r.judge_score !== undefined ? ` · ${td(locale, "judgeScore", "judge {score}", { score: String(r.judge_score) })}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        }
        assets={
          <section className="panel space-y-4">
            <h2 className="font-semibold">{td(locale, "versionsByChannel", "Versions by channel")}</h2>
            {!assets.length ? (
              <EmptyState compact icon="page" title={td(locale, "noVersionsYet", "No channel versions yet")} message={td(locale, "noVersionsBody", "After a run, the version prepared for each channel (Facebook post, Instagram caption, story, and so on) will show here.")} />
            ) : (
              <ul className="space-y-3 text-sm">
                {assets.map((a) => (
                  <li key={a.id} className="space-y-1 border-b border-stroke pb-3 last:border-0">
                    <div className="flex flex-wrap justify-between gap-2">
                      <span>
                        {a.platform} · {a.form}
                        {a.template_id ? ` · ${a.template_id}` : ""}
                      </span>
                      <span>{a.status}</span>
                    </div>
                    <p className="break-words text-foreground/70">{a.text.slice(0, 280)}</p>
                    <p className="text-xs text-muted">
                      {td(locale, "sourceLabel", "Source: {source}", { source: a.source })}
                      {a.series_id ? ` · ${td(locale, "seriesPart", "series {id}… part {part} of {total}", { id: a.series_id.slice(0, 8), part: String(a.series_part), total: String(a.series_total) })}` : ""}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        }
      />
    </>
  );
}
