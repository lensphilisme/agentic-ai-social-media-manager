"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import type { PickerFamily } from "@/lib/template-catalog";

export {
  LEGACY_QUOTE_IDS,
  STORY_TEMPLATE_IDS,
  deriveTemplateCompat,
  legacySelectionFromMix,
  prefetchTemplateCatalog,
  useTemplateCatalog,
  type PickerFamily,
  type PickerTemplate,
} from "@/lib/template-catalog";
import { cleanDescription } from "@/lib/template-names";
import { LazyPreviewImage } from "@/components/LazyPreviewImage";
import { filterTemplateFamilies, type TemplateFilter } from "@/lib/studio-speed";
import { CardGridSkeleton, ErrorRetry } from "@/components/Skeleton";

/**
 * Registry-driven template picker (2026-12-14 audit item 2): every
 * family — Quote/Image, Carousel, Video, Motion, Story — with previews
 * and human names, grouped in collapsible sections. Each preview loads only when its card
 * nears the viewport (LazyPreviewImage), not all at once per family.
 */
export function TemplatePicker({
  families,
  catalogError,
  retryCatalog,
  selected,
  onChange,
}: {
  families: PickerFamily[];
  catalogError?: string;
  retryCatalog?: () => void;
  selected: string[];
  onChange: (next: string[]) => void;
}) {
  const [openFamily, setOpenFamily] = useState<string>("quote");
  // Wave 29: search + filter across all ~54 templates. Typing or picking
  // a chip shows matches in every family at once (no opening 5 sections
  // and scrolling each grid to find one template).
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<TemplateFilter>("all");
  const searchRef = useRef<HTMLInputElement>(null);
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [favorites, setFavorites] = useState<string[]>([]);
  const [recent, setRecent] = useState<string[]>([]);
  useEffect(() => {
    let mounted = true;
    apiGetJson<{ favorites: string[]; recent: { template_key: string }[] }>("/templates/preferences")
      .then((data) => {
        if (!mounted) return;
        setFavorites(data.favorites || []);
        setRecent((data.recent || []).map((r) => r.template_key));
      })
      .catch(() => { /* shortcuts are optional; picker still works */ });
    return () => { mounted = false; };
  }, []);
  const byId = useMemo(
    () => new Map(families.flatMap((f) => f.templates.map((t) => [t.id, t] as const))),
    [families],
  );
  const selectedSet = useMemo(() => new Set(selected), [selected]);
  const favoriteSet = useMemo(() => new Set(favorites), [favorites]);
  const recentSet = useMemo(() => new Set(recent), [recent]);
  const filtering = query.trim() !== "" || filter !== "all";
  const visibleFamilies = useMemo(
    () => filterTemplateFamilies(families, query, filter, {
      favourites: favoriteSet, recent: recentSet, selected: selectedSet,
    }),
    [families, query, filter, favoriteSet, recentSet, selectedSet],
  );
  const shownCount = visibleFamilies.reduce((n, f) => n + f.templates.length, 0);
  const totalCount = families.reduce((n, f) => n + f.templates.length, 0);
  const shownIds = visibleFamilies.flatMap((f) => f.templates.map((t) => t.id));
  function toggleFavorite(id: string) {
    const next = !favorites.includes(id);
    setFavorites(next ? [...favorites, id] : favorites.filter((x) => x !== id));
    apiPostJson("/templates/preferences", { template_key: id, favorite: next }).catch(() => {
      setFavorites(favorites);
    });
  }
  function toggle(id: string) {
    const adding = !selected.includes(id);
    onChange(adding ? [...selected, id] : selected.filter((x) => x !== id));
    if (adding) {
      setRecent([id, ...recent.filter((x) => x !== id)].slice(0, 12));
      apiPostJson("/templates/preferences", { template_key: id, used: true }).catch(() => {});
    }
  }
  const shortcutRow = (label: string, ids: string[]) => {
    const items = ids.filter((id) => byId.has(id));
    if (!items.length) return null;
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-muted">{label}</span>
        {items.map((id) => (
          <button key={id} type="button" aria-pressed={selectedSet.has(id)}
            onClick={() => toggle(id)}
            className={`min-h-11 rounded-full border px-3 py-1 text-xs ${selectedSet.has(id) ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] text-foreground" : "border-stroke bg-surface text-foreground/80 hover:bg-surface-2"}`}>
            {byId.get(id)?.name || id}
          </button>
        ))}
      </div>
    );
  };

  if (catalogError) {
    return (
      <ErrorRetry
        message={`Template catalog failed to load (${catalogError}). You can continue — defaults will be used.`}
        onRetry={retryCatalog ?? (() => window.location.reload())}
        retryLabel="Retry catalog"
      />
    );
  }
  if (!families.length) {
    return <CardGridSkeleton label="Loading templates…" cards={4} />;
  }

  const motionTemplates = families.find((f) => f.id === "motion")?.templates ?? [];
  const motionAuto = motionTemplates.filter((t) => t.autonomous).length;

  return (
    <div className="space-y-2">
      <p className="text-xs text-muted">
        {selected.length
          ? `${selected.length} template${selected.length === 1 ? "" : "s"} selected. Picks guide autonomous posts — video picks and motion templates badged "Auto-renders" are made and scheduled for you; motion templates badged "Needs upload" post automatically only after you add media in Templates → Media pools. Leave a family empty for defaults.`
          : "Nothing selected — autonomous posts use default quote/carousel/story templates. Select video templates (or motion templates badged \"Auto-renders\") to have them rendered and scheduled automatically."}
      </p>
      {!filtering ? shortcutRow("★ Favourites", favorites) : null}
      {!filtering ? shortcutRow("Recently used", recent) : null}
      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="template-picker-search">Search templates</label>
        <input
          id="template-picker-search"
          ref={searchRef}
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Escape") { setQuery(""); } }}
          placeholder="Search templates — name, style, family…"
          className="min-h-11 min-w-0 flex-1 rounded-lg border border-stroke bg-surface px-3 py-2 text-sm text-foreground"
        />
        {query ? (
          <button type="button" onClick={() => { setQuery(""); searchRef.current?.focus(); }}
            className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2">
            Clear search
          </button>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter templates">
        {([
          ["all", "All", totalCount],
          ["favourites", "★ Favourites", favorites.filter((id) => byId.has(id)).length],
          ["recent", "Recent", recent.filter((id) => byId.has(id)).length],
          ["selected", "Selected", selected.length],
          ["auto", "Auto-renders", families.flatMap((f) => f.templates).filter((t) => t.autonomous === true).length],
          ["needs-upload", "Needs upload", families.flatMap((f) => f.templates).filter((t) => t.autonomous === false).length],
        ] as [TemplateFilter, string, number][]).map(([id, label, count]) => (
          <button key={id} type="button" aria-pressed={filter === id}
            onClick={() => setFilter(id)}
            className={`min-h-11 rounded-full border px-3 py-1 text-xs ${filter === id ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] text-foreground" : "border-stroke bg-surface text-foreground/80 hover:bg-surface-2"}`}>
            {label} ({count})
          </button>
        ))}
        <span className="text-xs text-muted" role="status">
          {filtering ? `Showing ${shownCount} of ${totalCount}` : `${totalCount} templates`}
        </span>
        {filtering && shownIds.length ? (
          <>
            <button type="button"
              onClick={() => onChange([...new Set([...selected, ...shownIds])])}
              className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2">
              Select all shown ({shownIds.length})
            </button>
            <button type="button"
              onClick={() => onChange(selected.filter((id) => !shownIds.includes(id)))}
              className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2">
              Clear shown
            </button>
          </>
        ) : null}
      </div>
      {filtering && shownCount === 0 ? (
        <p className="rounded-lg border border-stroke bg-inset px-3 py-2 text-xs text-muted" role="status">
          No templates match{query.trim() ? ` “${query.trim()}”` : ""} in this filter.{" "}
          <button type="button" className="underline"
            onClick={() => { setQuery(""); setFilter("all"); searchRef.current?.focus(); }}>
            Show all {totalCount} templates
          </button>
        </p>
      ) : null}
      {visibleFamilies.map(({ family, templates: shownTemplates }) => {
        const open = filtering || openFamily === family.id;
        const chosen = family.templates.filter((t) => selectedSet.has(t.id)).length;
        return (
          <div key={family.id} className="rounded-xl border border-stroke bg-surface-2/40">
            <button
              type="button"
              aria-expanded={open}
              aria-controls={open ? `template-family-${uid}-${family.id}` : undefined}
              onClick={() => setOpenFamily(open ? "" : family.id)}
              className="flex min-h-11 w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm font-medium text-foreground"
            >
              <span>
                {family.label}
                <span className="ml-2 text-xs font-normal text-muted">
                  {filtering ? `${shownTemplates.length} of ${family.templates.length}` : family.templates.length} templates{chosen ? ` · ${chosen} selected` : ""}
                </span>
              </span>
              <span aria-hidden="true" className="text-muted">{open ? "▾" : "▸"}</span>
            </button>
            {open ? (
              <div id={`template-family-${uid}-${family.id}`} className="space-y-2 px-3 pb-3">
                {family.id === "video" ? (
                  <p className="rounded-lg border border-stroke bg-inset px-3 py-2 text-xs text-muted">Automatic templates — selected picks are made, quality-checked and scheduled for you, one at a time. You can also create one by hand in Content Studio.</p>
                ) : family.id === "motion" ? (
                  <p className="rounded-lg border border-stroke bg-inset px-3 py-2 text-xs text-muted">{motionAuto} of {motionTemplates.length} motion templates make themselves for you today (a fresh script each post, one at a time) — look for the &quot;Auto-renders&quot; badge. Product videos and raw footage use only your own uploads (Templates → Media pools) and are badged &quot;Needs upload&quot; until media is ready; AI art never stands in for your product or footage.</p>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2"
                    onClick={() =>
                      onChange([...new Set([...selected, ...shownTemplates.map((t) => t.id)])])
                    }
                  >
                    Select all {family.label}
                  </button>
                  <button
                    type="button"
                    className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2"
                    onClick={() =>
                      onChange(selected.filter((id) => !shownTemplates.some((t) => t.id === id)))
                    }
                  >
                    Clear {family.label}
                  </button>
                </div>
                <div className="cv-grid grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                  {shownTemplates.map((t) => {
                    const checked = selectedSet.has(t.id);
                    return (
                      <div
                        key={t.id}
                        className={`flex flex-col gap-1 rounded-xl border p-2 text-xs transition ${
                          checked
                            ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)]"
                            : "border-stroke bg-surface hover:bg-surface-2"
                        }`}
                      >
                        <span className="flex min-h-11 items-start gap-2">
                          <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2">
                          <input
                            type="checkbox"
                            className="mt-0.5 h-5 w-5 shrink-0"
                            checked={checked}
                            onChange={() => toggle(t.id)}
                          />
                          <span className="min-w-0">
                            <span className="block font-medium text-foreground">{t.name}</span>
                            {t.autonomous !== undefined ? (
                              <>
                              <span
                                className="mt-0.5 inline-block rounded-full border border-stroke px-1.5 py-0.5 text-[10px] font-medium text-muted"
                                title={t.autonomous ? (t.autonomous_note || (t.autonomous_mode === "pool" ? "Auto-renders from your uploaded media pool" : t.autonomous_mode === "gateway-art" ? "Auto-renders with AI-generated art per beat" : "Renders autonomously")) : t.autonomous_note ? `Needs upload — it ${t.autonomous_note}` : "Needs upload"}
                              >
                                {t.autonomous ? "Auto-renders" : "Needs upload"}
                              </span>
                              {!t.autonomous && t.pool_kind ? (
                                <a
                                  href="/templates"
                                  className="ml-1 mt-0.5 inline-block rounded-full border border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] px-1.5 py-0.5 text-[10px] font-medium text-foreground"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  Upload {t.pool_kind} media
                                </a>
                              ) : null}
                              </>
                            ) : null}
                            <span className="mt-0.5 line-clamp-2 block text-muted">
                              {cleanDescription(t.description || "")}
                            </span>
                          </span>
                          </label>
                          <button type="button" aria-pressed={favoriteSet.has(t.id)}
                            aria-label={`${favoriteSet.has(t.id) ? "Remove" : "Add"} ${t.name} ${favoriteSet.has(t.id) ? "from" : "to"} favourites`}
                            onClick={() => toggleFavorite(t.id)}
                            className="min-h-11 min-w-11 shrink-0 rounded-lg border border-stroke bg-surface text-base text-foreground/80 hover:bg-surface-2">
                            <span aria-hidden="true">{favoriteSet.has(t.id) ? "★" : "☆"}</span>
                          </button>
                        </span>
                        <LazyPreviewImage
                          path={t.preview_path}
                          alt={`${t.name} preview`}
                          className="aspect-[4/5] w-full rounded-lg border border-stroke object-cover"
                          placeholderClassName="aspect-[4/5] w-full rounded-lg"
                        />
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
