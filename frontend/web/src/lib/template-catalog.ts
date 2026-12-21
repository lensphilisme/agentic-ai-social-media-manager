"use client";

import { useEffect, useState } from "react";
import { apiGetJson } from "@/lib/api";
import { bool, cleanRows, isRec, numOrNull, str } from "@/lib/api-shape";

/**
 * Template catalog types + shared loader (Wave 21 split from
 * TemplatePicker.tsx so wizard/editor pages can load the catalog and
 * compat helpers without pulling the whole picker UI into their
 * initial chunk — the picker itself is next/dynamic there).
 */

export type PickerTemplate = {
  id: string;
  name: string;
  description: string;
  preview_path: string;
  /** True when the template can auto-render for this user today
   * (script, gateway-art, ready pool, or plain render). */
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
// Wave 90: split-string form — same ids/order, fewer sync bytes on
// routes importing the catalog helpers (agents/new headroom).
export const LEGACY_QUOTE_IDS =
  "quote_1_black_serif_big quote_2_white_minimal_left quote_3_photo_bold_center quote_4_photo_bottom_center quote_5_paper_angle quote_6_sunset_serif quote_7_handdrawn quote_8_black_center quote_9_white_center twitter_light twitter_dark".split(" ");
export const STORY_TEMPLATE_IDS =
  "twitter_dark twitter_light text_only story_9_16 story_headline".split(" ");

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
  if (!mix || typeof mix !== "object" || Array.isArray(mix)) return [];
  return LEGACY_QUOTE_IDS.filter((id) => Number(mix[id] ?? 0) > 0);
}

/**
 * Wave 21: the catalog is shared module-wide. Wizard steps, the
 * influencer editor, and picker remounts used to each refetch
 * /templates/picker (and flash "Loading templates…") on every mount.
 * One in-flight request, then a 60s cache; a failed load clears the
 * cache so the picker's Retry really retries.
 */
let catalogCache: { at: number; families: PickerFamily[] } | null = null;
let catalogInFlight: Promise<PickerFamily[]> | null = null;

function loadCatalog(): Promise<PickerFamily[]> {
  if (catalogCache && Date.now() - catalogCache.at < 60000) {
    return Promise.resolve(catalogCache.families);
  }
  if (!catalogInFlight) {
    catalogInFlight = apiGetJson<unknown>("/templates/picker")
      .then((data) => {
        // Wave 69: wrong-shape catalog = honest catalog error with
        // retry; bad families/templates drop instead of crashing
        // the picker/editor.
        if (!isRec(data) || !Array.isArray(data.families)) {
          throw new Error("The template catalog could not be loaded — try again in a moment.");
        }
        const families = cleanRows(data.families, (fam) => {
          const id = str(fam.id, "", 100);
          if (!id) return null;
          const templates = cleanRows(fam.templates, (tpl) => {
            const tplId = str(tpl.id, "", 200);
            if (!tplId) return null;
            return {
              id: tplId, name: str(tpl.name, tplId, 200),
              description: str(tpl.description, "", 1000),
              preview_path: str(tpl.preview_path, "", 500),
              autonomous: bool(tpl.autonomous),
              autonomous_mode: typeof tpl.autonomous_mode === "string" ? tpl.autonomous_mode : null,
              autonomous_note: typeof tpl.autonomous_note === "string" ? tpl.autonomous_note.slice(0, 500) : null,
              pool_kind: typeof tpl.pool_kind === "string" ? tpl.pool_kind : null,
              pool_count: numOrNull(tpl.pool_count),
              pool_min_items: numOrNull(tpl.pool_min_items),
            } satisfies PickerTemplate;
          }, (tpl) => tpl.id).rows;
          return { id, label: str(fam.label, id, 200), templates } satisfies PickerFamily;
        }, (fam) => fam.id).rows;
        catalogCache = { at: Date.now(), families };
        return families;
      })
      .finally(() => {
        catalogInFlight = null;
      });
  }
  return catalogInFlight;
}

/** Warm the catalog on hover/focus intent (nav, wizard Next). */
export function prefetchTemplateCatalog(): void {
  void loadCatalog().catch(() => { /* the picker surfaces the error */ });
}

export function useTemplateCatalog() {
  const [families, setFamilies] = useState<PickerFamily[]>(() => catalogCache?.families ?? []);
  const [catalogError, setCatalogError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let mounted = true;
    loadCatalog()
      .then((loaded) => {
        if (mounted) {
          setFamilies(loaded);
          setCatalogError("");
        }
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
  }, [attempt]);
  const retryCatalog = () => {
    catalogCache = null;
    setCatalogError("");
    setAttempt((n) => n + 1);
  };
  return { families, catalogError, retryCatalog };
}

