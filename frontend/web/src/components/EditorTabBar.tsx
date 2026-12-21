"use client";

/**
 * Wave 71: EditorTabBar lives in its own module. It used to be
 * exported from InfluencerEditor.tsx, so AgentEditor importing the
 * tab bar dragged the whole influencer editor (caption styles panel
 * included) into the /agents/[id] sync chunk.
 */
import { TabScroller } from "@/components/TabScroller";
import { useRovingTabs } from "@/components/useRovingTabs";

/**
 * Tab bar shared by the influencer editor and the influencer detail page.
 * Same pill styling as components/SectionTabs.tsx, but panels are kept
 * mounted-but-hidden (not unmounted) so switching tabs never discards
 * unsaved edits inside a section.
 */
export function EditorTabBar({
  tabs,
  active,
  onChange,
  label,
  idPrefix,
}: {
  tabs: readonly { id: string; label: string }[];
  active: string;
  onChange: (id: string) => void;
  label: string;
  /** Unique per tab bar on the page; panels use `${idPrefix}-panel-${id}`. */
  idPrefix: string;
}) {
  const roving = useRovingTabs(tabs.length, (i) => onChange(tabs[i].id));
  return (
    <TabScroller label={label}>
      {tabs.map((t, index) => (
        <button
          key={t.id}
          ref={roving.tabRef(index)}
          id={`${idPrefix}-tab-${t.id}`}
          type="button"
          role="tab"
          aria-selected={t.id === active}
          aria-controls={`${idPrefix}-panel-${t.id}`}
          tabIndex={t.id === active ? 0 : -1}
          onKeyDown={(e) => roving.onKeyDown(e, index)}
          onClick={() => onChange(t.id)}
          className={`min-h-11 shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
            t.id === active
              ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] text-success"
              : "border-stroke bg-surface text-muted hover:bg-surface-2"
          }`}
        >
          {t.label}
        </button>
      ))}
    </TabScroller>
  );
}

