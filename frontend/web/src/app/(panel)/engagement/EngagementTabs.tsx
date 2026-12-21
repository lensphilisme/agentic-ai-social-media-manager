"use client";

import type { ReactNode } from "react";
import { TabScroller } from "@/components/TabScroller";
import { useRovingTabs } from "@/components/useRovingTabs";
import { useUrlState } from "@/lib/url-state";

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
  // Wave 60: pushState + popstate (was replaceState, so Back left
  // the page instead of restoring the previous tab). Switching tabs
  // drops stale ?notice=/?error= banners from a form redirect so a
  // copied link shows the tab, not last submit's message.
  const [active, selectTab] = useUrlState<EngagementTab>(
    "tab", ["queue", "create", "bulk"], initialTab || "queue",
    { extraOnChange: () => ({ notice: null, error: null }) },
  );

  const roving = useRovingTabs(TABS.length, (i) => selectTab(TABS[i].id));

  return (
    <div className="space-y-5">
      <TabScroller label="Engagement sections">
        {TABS.map((t, index) => (
          <button
            key={t.id}
            ref={roving.tabRef(index)}
            id={`engagement-tab-${t.id}`}
            type="button"
            role="tab"
            aria-selected={t.id === active}
            aria-controls={`engagement-panel-${t.id}`}
            tabIndex={t.id === active ? 0 : -1}
            onKeyDown={(e) => roving.onKeyDown(e, index)}
            onClick={() => selectTab(t.id)}
            className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
              t.id === active
                ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] text-success"
                : "border-stroke bg-surface text-muted hover:bg-surface-2 hover:text-foreground"
            }`}
          >
            {t.label}
          </button>
        ))}
      </TabScroller>

      <div id="engagement-panel-queue" role="tabpanel" aria-labelledby="engagement-tab-queue" hidden={active !== "queue"}>
        {queue}
      </div>

      <div id="engagement-panel-create" role="tabpanel" aria-labelledby="engagement-tab-create" hidden={active !== "create"}>
        {create}
      </div>

      <div id="engagement-panel-bulk" role="tabpanel" aria-labelledby="engagement-tab-bulk" hidden={active !== "bulk"}>
        {bulk}
      </div>
    </div>
  );
}
