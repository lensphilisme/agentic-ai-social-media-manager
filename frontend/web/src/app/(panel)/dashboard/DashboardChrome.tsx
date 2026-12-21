"use client";

/**
 * Wave 55: dashboard headers/actions/stats in the UI language.
 * The page stays a server component (data fetch); this client shell
 * renders everything with words on it, and server-rendered widgets
 * (onboarding, needs-attention, quota, top comments — still English
 * bodies) arrive as slots so their order on the page is unchanged.
 */
import type { ReactNode } from "react";
import Link from "next/link";
import { ActionButton } from "@/components/ActionButton";
import { MetricLineChart } from "@/components/MetricLineChart";
import { StatCard } from "@/components/StatCard";
import { TopBar } from "@/components/TopBar";
import { useLocale } from "@/components/useLocale";
import { localizedNavigation, t } from "@/lib/i18n";

export type DashboardChromeProps = {
  loaded: boolean;
  pagesConnected: number;
  activeAgents: number;
  pagesValue: number | null;
  agentsValue: number | null;
  pendingApprovals: number | null;
  scheduledUpcoming: number;
  topicsNew: number | null;
  topicSources: number;
  hasFollowersSeries: boolean;
  points: { x: string; y: number }[];
  middle: ReactNode;
  bottom: ReactNode;
};

export function DashboardChrome(props: DashboardChromeProps) {
  const [locale] = useLocale();
  const navLabel = (href: string, fallback: string) =>
    localizedNavigation(locale).find((n) => n.href === href)?.label ?? fallback;
  const { pagesConnected, activeAgents } = props;

  return (
    <div className="space-y-4 sm:space-y-7">
      <TopBar
        title={navLabel("/dashboard", "Dashboard")}
        right={
          <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap sm:items-start sm:justify-end [&_button]:w-full sm:[&_button]:w-auto">
            {/* Wave 56: primary spans the row, the other four pair up
                2-col — was 5 full-width rows under 480px. */}
            <Link href="/studio?tab=manual" className="action action-primary col-span-2 min-h-11 justify-center sm:col-span-1" aria-keyshortcuts="n">{t(locale, "createPost")}</Link>
            <Link href="/studio?tab=ai" className="action min-h-11 justify-center">{t(locale, "generateWithAi")}</Link>
            <ActionButton label={t(locale, "refreshAnalytics")} endpoint="/analytics/tick" disabled={pagesConnected === 0} disabledReason={pagesConnected === 0 ? t(locale, "connectPageFirst") : undefined} />
            <ActionButton label={t(locale, "runSchedulerNow")} endpoint="/scheduler/tick" disabled={activeAgents === 0} disabledReason={activeAgents === 0 ? t(locale, "createAgentFirst") : undefined} />
            <ActionButton label={t(locale, "runAllAgents")} endpoint="/orchestrator/tick" disabled={activeAgents === 0} disabledReason={activeAgents === 0 ? t(locale, "createAgentFirst") : undefined} />
          </div>
        }
      />

      {!props.loaded ? <div role="alert" className="rounded-2xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-4 text-sm leading-relaxed text-danger">{t(locale, "dashboardLoadError")}</div> : null}

      {props.middle}

      <section aria-label={t(locale, "keyNumbers")} className="grid grid-cols-1 gap-4 min-[480px]:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label={t(locale, "totalPagesConnected")}
          href="/pages"
          value={props.pagesValue ?? "-"}
          note={t(locale, "pagesNote")}
          accent="amber"
        />
        <StatCard
          label={t(locale, "activeAgents")}
          href="/agents"
          value={props.agentsValue ?? "-"}
          note={t(locale, "activeAgentsNote")}
          accent="mint"
        />
        <StatCard
          label={t(locale, "approvalsPending")}
          href="/studio"
          value={props.pendingApprovals ?? "-"}
          note={t(locale, "approvedScheduled", { count: String(props.scheduledUpcoming) })}
          accent="amber"
        />
        <StatCard
          label={t(locale, "topicsAvailable")}
          href="/topics"
          value={props.topicsNew ?? "-"}
          note={t(locale, "sourcesConnected", { count: String(props.topicSources) })}
          accent="rose"
        />
      </section>

      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <MetricLineChart title={props.hasFollowersSeries ? t(locale, "pageFollowers") : t(locale, "pageLikes")} points={props.points} emptyText={pagesConnected === 0 ? t(locale, "connectPageGrowth") : undefined} emptyHref={pagesConnected === 0 ? "/pages/connect" : undefined} emptyLabel={pagesConnected === 0 ? t(locale, "connectPage") : undefined} />
        </div>
        <div className="rounded-2xl border border-stroke bg-surface p-5 shadow-[var(--card-shadow)]">
          <h2 className="ds-eyebrow">{t(locale, "howItRuns")}</h2>
          <ul className="mt-3 space-y-2.5 text-sm leading-relaxed text-foreground/80">
            <li className="rounded-xl border border-stroke bg-inset p-3">
              <strong className="font-semibold text-foreground">{navLabel("/scheduler", "Scheduler")}</strong> — {t(locale, "howSchedulerBody")}
            </li>
            <li className="rounded-xl border border-stroke bg-inset p-3">
              <strong className="font-semibold text-foreground">{navLabel("/comments", "Comments")}</strong> — {t(locale, "howCommentsBody")}
            </li>
            <li className="rounded-xl border border-stroke bg-inset p-3">
              <strong className="font-semibold text-foreground">{navLabel("/engagement", "Engagement")}</strong> — {t(locale, "howEngagementBody")}
            </li>
          </ul>
          <p className="ds-meta mt-4">{t(locale, "howRunsNote")}</p>
        </div>
      </section>

      {props.bottom}
    </div>
  );
}
