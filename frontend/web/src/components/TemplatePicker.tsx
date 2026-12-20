"use client";

import { useEffect, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { cleanDescription } from "@/lib/template-names";
import { LazyPreviewImage } from "@/components/LazyPreviewImage";

export type PickerTemplate = {
  id: string;
  name: string;
  description: string;
  preview_path: string;
  /** Motion family only: true when the template can auto-render
   * for this user today (script, gateway-art, or ready pool). */
  autonomous?: boolean;
  /** Supply mode: script | gateway-art | pool. */
  autonomous_mode?: string | null;
  /** Why a motion template cannot auto-render yet (pool upload). */
  autonomous_note?: string | null;
  pool_kind?: string | null;
  pool_count?: number | null;
  pool_min_items?: number | null;
};
export type PickerFamily = { id: string; label: string; templates: PickerTemplate[] };

/** Legacy quote/story ids, for deriving compat fields from a selection. */
export const LEGACY_QUOTE_IDS = [
  "quote_1_black_serif_big",
  "quote_2_white_minimal_left",
  "quote_3_photo_bold_center",
  "quote_4_photo_bottom_center",
  "quote_5_paper_angle",
  "quote_6_sunset_serif",
  "quote_7_handdrawn",
  "quote_8_black_center",
  "quote_9_white_center",
  "twitter_light",
  "twitter_dark",
];
export const STORY_TEMPLATE_IDS = [
  "twitter_dark",
  "twitter_light",
  "text_only",
  "story_9_16",
  "story_headline",
];

/** Map a picker selection onto the legacy renderer fields. */
export function deriveTemplateCompat(selected: string[]): {
  quote_template_mix: Record<string, number>;
  story_template: string | null;
} {
  const quote_template_mix = Object.fromEntries(
    LEGACY_QUOTE_IDS.map((id) => [id, selected.includes(id) ? 1 : 0]),
  );
  const story_template = selected.find((id) => STORY_TEMPLATE_IDS.includes(id)) ?? null;
  return { quote_template_mix, story_template };
}

/** Preselect legacy quote ids from an existing agent's quote mix. */
export function legacySelectionFromMix(mix: Record<string, number> | undefined): string[] {
  if (!mix) return [];
  return LEGACY_QUOTE_IDS.filter((id) => Number(mix[id] ?? 0) > 0);
}

export function useTemplateCatalog() {
  const [families, setFamilies] = useState<PickerFamily[]>([]);
  const [catalogError, setCatalogError] = useState("");
  useEffect(() => {
    let mounted = true;
    apiGetJson<{ families: PickerFamily[] }>("/templates/picker")
      .then((data) => {
        if (mounted) setFamilies(data.families || []);
      })
      .catch((cause: unknown) => {
        if (mounted) {
          setCatalogError(
            cause instanceof Error ? cause.message : "Could not load the template catalog.",
          );
        }
      });
    return () => {
      mounted = false;
    };
  }, []);
  return { families, catalogError };
}

/**
 * Registry-driven template picker (2026-12-14 audit item 2): every
 * family — Quote/Image, Carousel, Video, Motion, Story — with previews
 * and human names, grouped in collapsible sections. Each preview loads only when its card
 * nears the viewport (LazyPreviewImage), not all at once per family.
 */
export function TemplatePicker({
  families,
  catalogError,
  selected,
  onChange,
}: {
  families: PickerFamily[];
  catalogError?: string;
  selected: string[];
  onChange: (next: string[]) => void;
}) {
  const [openFamily, setOpenFamily] = useState<string>("quote");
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
  const byId = new Map(families.flatMap((f) => f.templates.map((t) => [t.id, t] as const)));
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
          <button key={id} type="button" aria-pressed={selected.includes(id)}
            onClick={() => toggle(id)}
            className={`min-h-11 rounded-full border px-3 py-1 text-xs ${selected.includes(id) ? "border-emerald-400/70 bg-emerald-400/10 text-foreground" : "border-stroke bg-surface text-foreground/80 hover:bg-surface-2"}`}>
            {byId.get(id)?.name || id}
          </button>
        ))}
      </div>
    );
  };

  if (catalogError) {
    return (
      <p role="alert" className="rounded-xl border border-rose-400/40 bg-rose-400/10 px-3 py-2 text-sm text-danger">
        Template catalog failed to load ({catalogError}). You can continue — defaults will be used.
      </p>
    );
  }
  if (!families.length) {
    return <p className="text-sm text-muted">Loading templates…</p>;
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
      {shortcutRow("★ Favourites", favorites)}
      {shortcutRow("Recently used", recent)}
      {families.map((family) => {
        const open = openFamily === family.id;
        const chosen = family.templates.filter((t) => selected.includes(t.id)).length;
        return (
          <div key={family.id} className="rounded-xl border border-stroke bg-surface-2/40">
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpenFamily(open ? "" : family.id)}
              className="flex min-h-11 w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm font-medium text-foreground"
            >
              <span>
                {family.label}
                <span className="ml-2 text-xs font-normal text-muted">
                  {family.templates.length} templates{chosen ? ` · ${chosen} selected` : ""}
                </span>
              </span>
              <span aria-hidden="true" className="text-muted">{open ? "▾" : "▸"}</span>
            </button>
            {open ? (
              <div className="space-y-2 px-3 pb-3">
                {family.id === "video" ? (
                  <p className="rounded-lg border border-stroke bg-inset px-3 py-2 text-xs text-muted">Automatic templates — selected picks are made, quality-checked and scheduled for you, one at a time. You can also create one by hand in Content Studio.</p>
                ) : family.id === "motion" ? (
                  <p className="rounded-lg border border-stroke bg-inset px-3 py-2 text-xs text-muted">{motionAuto} of {motionTemplates.length} motion templates make themselves for you today (a fresh script each post, one at a time) — look for the "Auto-renders" badge. Product videos and raw footage use only your own uploads (Templates → Media pools) and are badged "Needs upload" until media is ready; AI art never stands in for your product or footage.</p>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2"
                    onClick={() =>
                      onChange([...new Set([...selected, ...family.templates.map((t) => t.id)])])
                    }
                  >
                    Select all {family.label}
                  </button>
                  <button
                    type="button"
                    className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2"
                    onClick={() =>
                      onChange(selected.filter((id) => !family.templates.some((t) => t.id === id)))
                    }
                  >
                    Clear {family.label}
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                  {family.templates.map((t) => {
                    const checked = selected.includes(t.id);
                    return (
                      <div
                        key={t.id}
                        className={`flex flex-col gap-1 rounded-xl border p-2 text-xs transition ${
                          checked
                            ? "border-emerald-400/70 bg-emerald-400/10"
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
                            {family.id === "motion" ? (
                              <>
                              <span
                                className="mt-0.5 inline-block rounded-full border border-stroke px-1.5 py-0.5 text-[10px] font-medium text-muted"
                                title={t.autonomous ? (t.autonomous_mode === "pool" ? "Auto-renders from your uploaded media pool" : t.autonomous_mode === "gateway-art" ? "Auto-renders with AI-generated art per beat" : "Renders autonomously from a fresh script each post") : t.autonomous_note ? `Needs upload — it ${t.autonomous_note}` : "Needs upload"}
                              >
                                {t.autonomous ? "Auto-renders" : "Needs upload"}
                              </span>
                              {!t.autonomous && t.pool_kind ? (
                                <a
                                  href="/templates"
                                  className="ml-1 mt-0.5 inline-block rounded-full border border-emerald-400/60 bg-emerald-400/10 px-1.5 py-0.5 text-[10px] font-medium text-foreground"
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
                          <button type="button" aria-pressed={favorites.includes(t.id)}
                            aria-label={`${favorites.includes(t.id) ? "Remove" : "Add"} ${t.name} ${favorites.includes(t.id) ? "from" : "to"} favourites`}
                            onClick={() => toggleFavorite(t.id)}
                            className="min-h-11 min-w-11 shrink-0 rounded-lg border border-stroke bg-surface text-base text-foreground/80 hover:bg-surface-2">
                            <span aria-hidden="true">{favorites.includes(t.id) ? "★" : "☆"}</span>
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
