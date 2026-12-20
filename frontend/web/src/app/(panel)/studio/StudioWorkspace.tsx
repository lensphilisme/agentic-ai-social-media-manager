"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { PostWorkspace } from "@/components/PostWorkspace";
import type { WorkspaceAgent, WorkspacePage } from "@/lib/workspace";
import { TabScroller } from "@/components/TabScroller";
import { useRovingTabs } from "@/components/useRovingTabs";

// Wave 6 bundle audit: ManualStudio (~1.6k lines) + StudioClient were
// statically imported and mounted hidden on every Studio load, so the
// default Saved tab paid for both. They now load on first visit to
// their tab and stay mounted afterwards (state preserved as before).
const TabLoading = () => (
  <p className="panel text-sm text-muted" role="status">Loading…</p>
);
const ManualStudio = dynamic(
  () => import("./ManualStudio").then((m) => m.ManualStudio),
  { loading: TabLoading });
const StudioClient = dynamic(
  () => import("./StudioClient").then((m) => m.StudioClient),
  { loading: TabLoading });

export type StudioTab = "saved" | "manual" | "ai";

const TABS: { id: StudioTab; label: string }[] = [
  { id: "saved", label: "Saved" },
  { id: "manual", label: "Manual Studio" },
  { id: "ai", label: "AI Studio" },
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
  const [active, setActive] = useState<StudioTab>(initialTab || "saved");
  const [visited, setVisited] = useState<StudioTab[]>([initialTab || "saved"]);
  const [revision, setRevision] = useState(0);

  const selectTab = (tab: StudioTab) => {
    setActive(tab);
    setVisited((prev) => (prev.includes(tab) ? prev : [...prev, tab]));
    // Keep the URL deep-linkable without a navigation (which would
    // re-run the server component and re-fetch workspace data).
    if (typeof window !== "undefined") {
      window.history.replaceState(null, "", `/studio?tab=${tab}`);
    }
  };

  const roving = useRovingTabs(TABS.length, (i) => selectTab(TABS[i].id));

  return (
    <div className="space-y-5">
      <TabScroller label="Studio sections">
        {TABS.map((t, index) => (
          <button
            key={t.id}
            ref={roving.tabRef(index)}
            id={`studio-tab-${t.id}`}
            type="button"
            role="tab"
            aria-selected={t.id === active}
            aria-controls={`studio-panel-${t.id}`}
            tabIndex={t.id === active ? 0 : -1}
            onKeyDown={(e) => roving.onKeyDown(e, index)}
            onClick={() => selectTab(t.id)}
            className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
              t.id === active
                ? "border-emerald-400/60 bg-emerald-400/15 text-success"
                : "border-stroke bg-white/[0.03] text-muted hover:bg-surface-2"
            }`}
          >
            {t.label}
          </button>
        ))}
      </TabScroller>

      <div id="studio-panel-saved" role="tabpanel" aria-labelledby="studio-tab-saved" hidden={active !== "saved"}>
        <div id="saved" className="scroll-mt-12">
          <PostWorkspace revision={revision} zone={zone} agentNames={agentNames} pageNames={pageNames} initialPostId={initialPostId} />
        </div>
      </div>

      <div id="studio-panel-manual" role="tabpanel" aria-labelledby="studio-tab-manual" hidden={active !== "manual"}>
        {visited.includes("manual") ? (
          <ManualStudio agents={agents} pages={pages} accountZone={zone} onCreated={() => setRevision((v) => v + 1)} />
        ) : null}
      </div>

      <div id="studio-panel-ai" role="tabpanel" aria-labelledby="studio-tab-ai" hidden={active !== "ai"}>
        <section id="generate" className="scroll-mt-12 space-y-4">
          <h2 className="text-lg font-semibold">Create new content</h2>
          {visited.includes("ai") ? (
            <StudioClient agents={agents} pages={pages} accountZone={zone} onCreated={() => setRevision((value) => value + 1)} onOpenSaved={() => selectTab("saved")} />
          ) : null}
        </section>
      </div>
    </div>
  );
}
