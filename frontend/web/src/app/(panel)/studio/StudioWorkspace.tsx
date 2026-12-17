"use client";

import { useState } from "react";
import { PostWorkspace } from "@/components/PostWorkspace";
import type { WorkspaceAgent, WorkspacePage } from "@/lib/workspace";
import { ManualStudio } from "./ManualStudio";
import { StudioClient } from "./StudioClient";
import { TabScroller } from "@/components/TabScroller";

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
 * All three flows stay mounted (hidden ones get `hidden`, not unmounted),
 * so switching tabs never resets ManualStudio / StudioClient wizard state.
 * The old page stacked all three flows vertically with anchor links
 * (#saved / #generate) — that stacking is gone.
 */
export function StudioWorkspace({ agents, pages, zone, agentNames, pageNames, initialTab, initialPostId }: Props) {
  const [active, setActive] = useState<StudioTab>(initialTab || "saved");
  const [revision, setRevision] = useState(0);

  const selectTab = (tab: StudioTab) => {
    setActive(tab);
    // Keep the URL deep-linkable without a navigation (which would
    // re-run the server component and re-fetch workspace data).
    if (typeof window !== "undefined") {
      window.history.replaceState(null, "", `/studio?tab=${tab}`);
    }
  };

  return (
    <div className="space-y-5">
      <TabScroller label="Studio sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={t.id === active}
            aria-controls={`studio-panel-${t.id}`}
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

      <div id="studio-panel-saved" role="tabpanel" hidden={active !== "saved"}>
        <div id="saved" className="scroll-mt-12">
          <PostWorkspace revision={revision} zone={zone} agentNames={agentNames} pageNames={pageNames} initialPostId={initialPostId} />
        </div>
      </div>

      <div id="studio-panel-manual" role="tabpanel" hidden={active !== "manual"}>
        <ManualStudio agents={agents} pages={pages} accountZone={zone} onCreated={() => setRevision((v) => v + 1)} />
      </div>

      <div id="studio-panel-ai" role="tabpanel" hidden={active !== "ai"}>
        <section id="generate" className="scroll-mt-12 space-y-4">
          <h2 className="text-lg font-semibold">Create new content</h2>
          <StudioClient agents={agents} pages={pages} accountZone={zone} onCreated={() => setRevision((value) => value + 1)} onOpenSaved={() => selectTab("saved")} />
        </section>
      </div>
    </div>
  );
}
