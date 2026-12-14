"use client";

import { useState, type ReactNode } from "react";
import { TabScroller } from "@/components/TabScroller";

export type EngagementTab = "queue" | "create" | "bulk";

const TABS: { id: EngagementTab; label: string }[] = [
  { id: "queue", label: "Queue" },
  { id: "create", label: "Create" },
  { id: "bulk", label: "Bulk" },
];

type Props = {
  queue: ReactNode;
  create: ReactNode;
  bulk: ReactNode;
  initialTab?: EngagementTab;
};

/**
 * One walkthrough per tab: exactly one flow is visible at a time.
 * All three flows stay mounted (hidden ones get `hidden`, not unmounted),
 * so switching tabs never wipes typed input in the Create / Bulk forms.
 * SectionTabs is deliberately not reused here — its default unmounts
 * inactive tabs; this reuses only its pill styling, same as the
 * Studio/Editors tabs. The old page stacked Queue + Create + Bulk
 * vertically (grid: Create/Bulk in a 420px column, Queue beside it).
 */
export function EngagementTabs({ queue, create, bulk, initialTab }: Props) {
  const [active, setActive] = useState<EngagementTab>(initialTab || "queue");

  const selectTab = (tab: EngagementTab) => {
    setActive(tab);
    // Keep the URL deep-linkable without a navigation (which would
    // re-run the server component and re-fetch tasks).
    if (typeof window !== "undefined") {
      window.history.replaceState(null, "", `/engagement?tab=${tab}`);
    }
  };

  return (
    <div className="space-y-5">
      <TabScroller label="Engagement sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={t.id === active}
            aria-controls={`engagement-panel-${t.id}`}
            onClick={() => selectTab(t.id)}
            className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
              t.id === active
                ? "border-emerald-400/60 bg-emerald-400/15 text-emerald-100"
                : "border-white/10 bg-white/[0.03] text-white/65 hover:bg-white/10"
            }`}
          >
            {t.label}
          </button>
        ))}
      </TabScroller>

      <div id="engagement-panel-queue" role="tabpanel" hidden={active !== "queue"}>
        {queue}
      </div>

      <div id="engagement-panel-create" role="tabpanel" hidden={active !== "create"}>
        {create}
      </div>

      <div id="engagement-panel-bulk" role="tabpanel" hidden={active !== "bulk"}>
        {bulk}
      </div>
    </div>
  );
}
