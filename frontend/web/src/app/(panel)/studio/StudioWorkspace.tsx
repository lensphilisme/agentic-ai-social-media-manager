"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import type { WorkspaceAgent, WorkspacePage } from "@/lib/workspace";
import { TabScroller } from "@/components/TabScroller";
import { TopBar } from "@/components/TopBar";
import { useRovingTabs } from "@/components/useRovingTabs";
import { useLocale } from "@/components/useLocale";
import { useUrlState } from "@/lib/url-state";
import { t, type MessageKey } from "@/lib/i18n";

// Wave 6 bundle audit: ManualStudio (~1.6k lines) + StudioClient were
// statically imported and mounted hidden on every Studio load, so the
// default Saved tab paid for both. They now load on first visit to
// their tab and stay mounted afterwards (state preserved as before).
const TabLoading = () => {
  const [locale] = useLocale();
  return <p className="panel text-sm text-muted" role="status">{t(locale, "loading")}</p>;
};
const ManualStudio = dynamic(
  () => import("./ManualStudio").then((m) => m.ManualStudio),
  { loading: TabLoading });
// Wave 71: Saved is the default tab, but its workspace chunk no
// longer blocks hydration of the tab bar/header (scheduler already
// lazy-loads the same panel below its calendar). SSR still paints
// the saved posts; client-side tab returns show the loading panel.
const PostWorkspace = dynamic(
  () => import("@/components/PostWorkspace").then((m) => m.PostWorkspace),
  { loading: TabLoading });
const StudioClient = dynamic(
  () => import("./StudioClient").then((m) => m.StudioClient),
  { loading: TabLoading });

export type StudioTab = "saved" | "manual" | "ai";

const TABS: { id: StudioTab; labelKey: MessageKey }[] = [
  { id: "saved", labelKey: "tabSaved" },
  { id: "manual", labelKey: "tabManual" },
  { id: "ai", labelKey: "tabAi" },
];

type Props = {
  zone: string;
  agents: WorkspaceAgent[];
  pages: WorkspacePage[];
  agentNames: Record<number, string>;
  pageNames: Record<number, string>;
  initialTab?: StudioTab;
  initialPostId?: number;
};

/**
 * One walkthrough per tab: exactly one flow is visible at a time.
 * Manual/AI flows mount on first visit (lazy chunk), then stay mounted
 * (hidden, not unmounted), so switching tabs never resets wizard state.
 * The old page stacked all three flows vertically with anchor links
 * (#saved / #generate) — that stacking is gone.
 */
export function StudioWorkspace({ agents, pages, zone, agentNames, pageNames, initialTab, initialPostId }: Props) {
  const [locale] = useLocale();
  // Wave 60: ?tab= is pushState-synced (was replaceState, so Back
  // left Studio instead of restoring the previous tab) and popstate
  // restores it. Leaving Saved drops ?post= — a copied
  // ?tab=manual&post=N link would otherwise reopen Saved, because
  // the server gives ?post= precedence.
  const [active, setActiveTab] = useUrlState<StudioTab>(
    "tab", ["saved", "manual", "ai"], initialTab || "saved",
    { extraOnChange: (tab): Record<string, string | null> => (tab === "saved" ? {} : { post: null }) },
  );
  const [visited, setVisited] = useState<StudioTab[]>([initialTab || "saved"]);
  const [revision, setRevision] = useState(0);
  const selectTab = (tab: StudioTab) => {
    setVisited((prev) => [...new Set([...prev, active, tab])]);
    setActiveTab(tab);
  };
  // Back/Forward can activate a tab that was never clicked: its lazy
  // panel mounts because it is active, then stays via `visited` once
  // any tab is clicked; render checks below use both.
  const mounted = (tab: StudioTab) => visited.includes(tab) || active === tab;

  const roving = useRovingTabs(TABS.length, (i) => selectTab(TABS[i].id));

  // Wave 29: warm the Manual/AI chunk on hover/focus intent so the
  // first switch paints the flow instead of the Loading placeholder.
  const prefetchTab = (tab: StudioTab) => {
    if (visited.includes(tab)) return;
    if (tab === "manual") void import("./ManualStudio");
    if (tab === "ai") void import("./StudioClient");
  };

  return (
    <div className="space-y-5">
      {/* Wave 55: header lives here (client) so it follows UI language;
          deep Manual/AI/Saved bodies stay English for now. */}
      <TopBar title={t(locale, "contentStudio")} />
      <TabScroller label={t(locale, "studioSections")}>
        {TABS.map((tab, index) => (
          <button
            key={tab.id}
            ref={roving.tabRef(index)}
            id={`studio-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={tab.id === active}
            aria-controls={`studio-panel-${tab.id}`}
            tabIndex={tab.id === active ? 0 : -1}
            onKeyDown={(e) => roving.onKeyDown(e, index)}
            onPointerEnter={() => prefetchTab(tab.id)}
            onFocus={() => prefetchTab(tab.id)}
            onClick={() => selectTab(tab.id)}
            className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
              tab.id === active
                ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] text-success"
                : "border-stroke bg-surface text-muted hover:bg-surface-2"
            }`}
          >
            {t(locale, tab.labelKey)}
          </button>
        ))}
      </TabScroller>

      <div id="studio-panel-saved" role="tabpanel" aria-labelledby="studio-tab-saved" hidden={active !== "saved"}>
        <div id="saved" className="scroll-mt-12">
          <PostWorkspace revision={revision} zone={zone} agentNames={agentNames} pageNames={pageNames} initialPostId={initialPostId} />
        </div>
      </div>

      <div id="studio-panel-manual" role="tabpanel" aria-labelledby="studio-tab-manual" hidden={active !== "manual"}>
        {mounted("manual") ? (
          <ManualStudio agents={agents} pages={pages} accountZone={zone} onCreated={() => setRevision((v) => v + 1)} />
        ) : null}
      </div>

      <div id="studio-panel-ai" role="tabpanel" aria-labelledby="studio-tab-ai" hidden={active !== "ai"}>
        <section id="generate" className="scroll-mt-12 space-y-4">
          <h2 className="text-lg font-semibold">{t(locale, "createNewContent")}</h2>
          {mounted("ai") ? (
            <StudioClient agents={agents} pages={pages} accountZone={zone} onCreated={() => setRevision((value) => value + 1)} onOpenSaved={() => selectTab("saved")} />
          ) : null}
        </section>
      </div>
    </div>
  );
}
